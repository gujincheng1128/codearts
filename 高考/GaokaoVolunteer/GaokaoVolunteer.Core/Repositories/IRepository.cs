namespace GaokaoVolunteer.Core.Repositories;

/// <summary>
/// 泛型仓储接口，定义数据实体的基本 CRUD 操作
/// </summary>
/// <typeparam name="T">实体类型</typeparam>
public interface IRepository<T> where T : class
{
    /// <summary>
    /// 根据主键获取实体
    /// </summary>
    Task<T?> GetByIdAsync(int id);

    /// <summary>
    /// 获取所有实体
    /// </summary>
    Task<IEnumerable<T>> GetAllAsync();

    /// <summary>
    /// 新增实体并返回自增ID
    /// </summary>
    Task<int> AddAsync(T entity);

    /// <summary>
    /// 更新实体
    /// </summary>
    Task UpdateAsync(T entity);

    /// <summary>
    /// 根据主键删除实体
    /// </summary>
    Task DeleteAsync(int id);
}
