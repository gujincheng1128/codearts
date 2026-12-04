using System.Text;

Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);

var sjDir = @"D:\opencode\gz\高考\sj";
var gbk = Encoding.GetEncoding(936);

Console.OutputEncoding = gbk;
Console.WriteLine($"=== Listing {sjDir} (GBK encoded) ===");
var files = Directory.GetFiles(sjDir);
Array.Sort(files);
foreach (var f in files)
{
    var name = Path.GetFileName(f);
    var info = new FileInfo(f);
    Console.WriteLine($"  {name}  ({info.Length / 1024} KB)");
}
Console.WriteLine($"\nTotal: {files.Length} files");
