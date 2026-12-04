namespace GaokaoVolunteer.WPF.ViewModels;

internal class CandidateInfo
{
    public string Code { get; set; } = "";
    public string Name { get; set; } = "";
    public string Major { get; set; } = "";
    public int AdmissionScore { get; set; }
    public string PlanCount { get; set; } = "";
    public string Tuition { get; set; } = "";
    public string SubjectRequirement { get; set; } = "";
    public double TotalScore { get; set; }
    public string Level { get; set; } = "";
    public double Probability { get; set; }
}

internal class UniversityTag
{
    public bool Level985 { get; set; }
    public bool Level211 { get; set; }
    public bool DoubleFirstClass { get; set; }
}
