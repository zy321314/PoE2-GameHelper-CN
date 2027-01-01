using CampaignHelper;
using System.Text.Json;
using System.Text.Encodings.Web;

var data = args[0];
var guide = CampaignGuide.Parse(File.ReadAllText(Path.Join(data, "guide.json")), File.ReadAllText(Path.Join(data, "areas.json")));
var labels = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
foreach (var area in guide.Areas.Values) labels.Add(area.Name);
foreach (bool league in new[]{ true, false })
    foreach (bool optional in new[]{ true, false })
        foreach(var page in guide.PagesFor(new GuideFilter(league,optional)))
            foreach(var line in page.DetailedLines!) labels.Add(line.Text);
var options = new JsonSerializerOptions{WriteIndented = true, Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping};
var translations = File.Exists(args[1]) ? JsonSerializer.Deserialize<Dictionary<string,string>>(File.ReadAllText(args[1]))! : new();
var missing = labels.Where(l => !translations.ContainsKey(l)).ToArray();
Console.WriteLine($"Campaign labels {labels.Count}, missing {missing.Length}");
File.WriteAllText(args[2],JsonSerializer.Serialize(missing,options));
return missing.Length == 0 ? 0 : 1;
