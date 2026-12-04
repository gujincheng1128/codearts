namespace GaokaoVolunteer.Services;

public class AdmissionLineData
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string GroupCode { get; set; } = "";
    public string GroupName { get; set; } = "";
    public int AdmissionScore { get; set; }
    public int ChineseMathSum { get; set; }
    public int FirstSubject { get; set; }
}

public class MajorData
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string GroupCode { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string PlanCount { get; set; } = "0";
    public string Tuition { get; set; } = "—";
    public string SubjectRequirement { get; set; } = "";
}
