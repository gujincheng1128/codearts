using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 用户服务 - 登录、注册、考生档案管理
/// </summary>
public class UserService : IUserService
{
    private readonly DatabaseInitializer _dbInitializer;

    public UserService(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    /// <summary>
    /// 用户登录验证
    /// </summary>
    public async Task<User?> LoginAsync(string username, string password)
    {
        if (string.IsNullOrWhiteSpace(username) || string.IsNullOrWhiteSpace(password))
            return null;

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            using var cmd = new SqliteCommand("SELECT * FROM users WHERE username = @Username", connection);
            cmd.Parameters.AddWithValue("@Username", username);

            using var reader = await cmd.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                var storedHash = reader.GetString(2);
                if (!PasswordHelper.Verify(password, storedHash)) return null;

                var user = new User
                {
                    Id = reader.GetInt32(0),
                    Username = reader.GetString(1),
                    Password = storedHash,
                    Role = reader.GetString(3),
                    Phone = reader.IsDBNull(4) ? "" : reader.GetString(4),
                    Email = reader.IsDBNull(5) ? "" : reader.GetString(5),
                    CreatedAt = reader.GetDateTime(6),
                    LastLoginAt = reader.IsDBNull(7) ? DateTime.MinValue : reader.GetDateTime(7)
                };

                await UpdateLastLoginAsync(connection, user.Id);
                return user;
            }

            return null;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"LoginAsync 失败: {ex.Message}");
            return null;
        }
    }

    /// <summary>
    /// 用户注册
    /// </summary>
    /// <exception cref="InvalidOperationException">用户名已存在</exception>
    public async Task<User> RegisterAsync(User user)
    {
        ArgumentNullException.ThrowIfNull(user);
        ArgumentException.ThrowIfNullOrEmpty(user.Username);
        ArgumentException.ThrowIfNullOrEmpty(user.Password);

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            if (await IsUsernameExistsAsync(connection, user.Username))
                throw new InvalidOperationException($"用户名 '{user.Username}' 已存在");

            var sql = @"
                INSERT INTO users (username, password, role, phone, email)
                VALUES (@Username, @Password, @Role, @Phone, @Email);
                SELECT last_insert_rowid();
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@Username", user.Username);
            cmd.Parameters.AddWithValue("@Password", PasswordHelper.Hash(user.Password));
            cmd.Parameters.AddWithValue("@Role", string.IsNullOrWhiteSpace(user.Role) ? "user" : user.Role);
            cmd.Parameters.AddWithValue("@Phone", user.Phone ?? "");
            cmd.Parameters.AddWithValue("@Email", user.Email ?? "");

            user.Id = Convert.ToInt32(await cmd.ExecuteScalarAsync());
            user.CreatedAt = DateTime.Now;

            return user;
        }
        catch (InvalidOperationException)
        {
            throw;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"RegisterAsync 失败: {ex.Message}");
            throw new InvalidOperationException($"注册失败：{ex.Message}", ex);
        }
    }

    /// <summary>
    /// 获取考生档案
    /// </summary>
    public async Task<StudentProfile?> GetStudentProfileAsync(int userId)
    {
        if (userId <= 0) return null;

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = "SELECT * FROM student_profiles WHERE user_id = @UserId";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@UserId", userId);

            using var reader = await cmd.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                return new StudentProfile
                {
                    Id = reader.GetInt32(0),
                    UserId = reader.GetInt32(1),
                    Name = reader.IsDBNull(2) ? "" : reader.GetString(2),
                    IdCard = reader.IsDBNull(3) ? "" : reader.GetString(3),
                    Province = reader.IsDBNull(4) ? "" : reader.GetString(4),
                    SubjectType = reader.IsDBNull(5) ? "" : reader.GetString(5),
                    Score = reader.IsDBNull(6) ? 0 : reader.GetInt32(6),
                    Rank = reader.IsDBNull(7) ? 0 : reader.GetInt32(7),
                    ExamYear = reader.IsDBNull(8) ? DateTime.Now : new DateTime(reader.GetInt32(8), 1, 1)
                };
            }

            return null;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetStudentProfileAsync 失败: {ex.Message}");
            return null;
        }
    }

    /// <summary>
    /// 保存考生档案
    /// </summary>
    public async Task SaveStudentProfileAsync(StudentProfile profile)
    {
        ArgumentNullException.ThrowIfNull(profile);

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = @"
                INSERT OR REPLACE INTO student_profiles
                (id, user_id, name, id_card, province, subject_type, score, rank, exam_year)
                VALUES
                (@Id, @UserId, @Name, @IdCard, @Province, @SubjectType, @Score, @Rank, @ExamYear)
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@Id", profile.Id);
            cmd.Parameters.AddWithValue("@UserId", profile.UserId);
            cmd.Parameters.AddWithValue("@Name", profile.Name ?? "");
            cmd.Parameters.AddWithValue("@IdCard", profile.IdCard ?? "");
            cmd.Parameters.AddWithValue("@Province", profile.Province ?? "");
            cmd.Parameters.AddWithValue("@SubjectType", profile.SubjectType ?? "");
            cmd.Parameters.AddWithValue("@Score", profile.Score);
            cmd.Parameters.AddWithValue("@Rank", profile.Rank);
            cmd.Parameters.AddWithValue("@ExamYear", profile.ExamYear.Year);

            await cmd.ExecuteNonQueryAsync();
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"SaveStudentProfileAsync 失败: {ex.Message}");
            throw new InvalidOperationException($"保存考生档案失败：{ex.Message}", ex);
        }
    }

    private static async Task<bool> IsUsernameExistsAsync(SqliteConnection connection, string username)
    {
        using var cmd = new SqliteCommand("SELECT COUNT(*) FROM users WHERE username = @Username", connection);
        cmd.Parameters.AddWithValue("@Username", username);
        return Convert.ToInt32(await cmd.ExecuteScalarAsync()) > 0;
    }

    private static async Task UpdateLastLoginAsync(SqliteConnection connection, int userId)
    {
        try
        {
            using var cmd = new SqliteCommand(
                "UPDATE users SET last_login_at = @Time WHERE id = @Id", connection);
            cmd.Parameters.AddWithValue("@Time", DateTime.Now);
            cmd.Parameters.AddWithValue("@Id", userId);
            await cmd.ExecuteNonQueryAsync();
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"UpdateLastLoginAsync 失败: {ex.Message}");
        }
    }
}
