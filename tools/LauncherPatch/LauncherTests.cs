using System.Reflection;
using System.Runtime.Loader;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

// Exercise the final DLL after every build. Never call Main, Show, OnFormLoad,
// download services, process launchers or cleanup on the real installation tree.
internal static class LauncherTests
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
    static int assertions;
    static void Require(bool value, string message)
    {
        assertions++;
        if (!value) throw new InvalidDataException(message);
    }
    static object? Invoke(Type t, object? obj, string name, params object?[] args) =>
        t.GetMethod(name, All)!.Invoke(obj, args);
    static void Equal(string expected, string? actual, string context) =>
        Require(expected == actual, $"{context}: expected [{expected}], got [{actual}]");

    public static void Run(string root, Catalog text, HashSet<string> plugins, string? report, string? preview)
    {
        string launcher = Path.Combine(root, "GameHelper.App.dll");
        AssemblyLoadContext.Default.Resolving += (context, name) => {
            var path = Path.Combine(root, name.Name + ".dll");
            return File.Exists(path) ? context.LoadFromAssemblyPath(path) : null;
        };
        var assembly = AssemblyLoadContext.Default.LoadFromAssemblyPath(launcher);
        Type T(string name) => assembly.GetType("Launcher." + name, true)!;
        var loc = T("LauncherLocalization");
        string Get(string en, string de = "Deutsch") => (string)Invoke(loc, null, "L", en, de)!;
        string Line(string raw) => (string)Invoke(T("ChangelogLocalization"), null, "ResolveLine", raw)!;
        void Toggle() => Invoke(loc, null, "ToggleLanguage");
        string Language() => loc.GetProperty("Language", All)!.GetValue(null)!.ToString()!;
        Equal("Chinese", Language(), "default language");
        foreach (var (en, zh) in text.ui) Equal(zh, Get(en), en);
        foreach (var (en, zh) in text.history) Equal(zh, Line(en + " || Deutsch"), en);
        foreach (var (en, zh) in text.templates)
        {
            var fields = new object[] { "1.2.3", "1.3.0", "46" };
            if (en.Contains('\n')) fields[en.Contains("{2}") ? 2 : 0] = "C:\\测试\\a $1 {0}.dll\r\nAccess denied";
            Equal(string.Format(zh, fields), Get(string.Format(en, fields)), en);
        }
        Equal("Message {42} $0", Line("Message {42} $0 || Hinweis"), "unknown remote notice");
        Equal("Update v1.2 available soon", Get("Update v1.2 available soon"), "no substring replacement");
        Equal("", Line("  "), "blank notice");
        using var h = JsonDocument.Parse(File.ReadAllText(Path.Combine(root, "changelog-history.json")));
        var entries = h.RootElement.GetProperty("releases");
        int historyLines = 0;
        foreach (var entry in entries.EnumerateArray())
        foreach (var raw in entry.GetProperty("changelog").EnumerateArray())
        {
            var s = raw.GetString()!;
            if (string.IsNullOrWhiteSpace(s)) continue;
            var result = Line(s);
            Require(Regex.IsMatch(result, "[一-鿿]") && !result.Contains("||"), "Review new release note: " + s);
            historyLines++;
        }
        Require(historyLines > 0, "No launcher history tested");
        Toggle();
        Equal("English", Language(), "switch to English");
        Equal("This update", Get("This update", "Dieses Update"), "English retained");
        Equal("Gordin Sync", Line("Gordin Sync || Aktualisierung"), "original announcement");
        Toggle();
        Equal("German", Language(), "switch to German");
        Equal("Dieses Update", Get("This update", "Dieses Update"), "German retained");
        Equal("Aktualisierung", Line("Gordin Sync || Aktualisierung"), "German announcement");
        Toggle();
        Equal("Chinese", Language(), "back to Chinese");
        VerifyCleanup(T("LegacyPluginCleanup"), plugins);
        VerifyForm(assembly, root, text, preview);
        var audit = new {
            defaultLanguage = "zh-CN", languages = new[] { "zh-CN", "en", "de" },
            captions = text.ui.Count, templates = text.templates.Count,
            releases = entries.GetArrayLength(), historyLines, pluginsPreserved = plugins.Count,
            cleanupRuns = 2, assertions,
            sha256 = Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(launcher)))
        };
        Console.WriteLine("Launcher verification: " + JsonSerializer.Serialize(audit));
        if (report != null) File.WriteAllText(report, JsonSerializer.Serialize(audit, new JsonSerializerOptions { WriteIndented = true }));
    }

    static void VerifyCleanup(Type cleanup, HashSet<string> plugins)
    {
        var actual = (string[])cleanup.GetField("LegacyFolders", All)!.GetValue(null)!;
        var allowed = new[] { "RuneforgeHelper", "FarmTracker" }.Where(n => !plugins.Contains(n)).ToArray();
        Require(actual.Length == allowed.Length && actual.ToHashSet().SetEquals(allowed), "Unexpected legacy cleanup list");
        Require(!plugins.Overlaps(actual), "Launcher would delete an active plugin");
        var temp = Directory.CreateTempSubdirectory("GameHelperCN-cleanup-");
        try
        {
            var preserve = plugins.Concat(new[] { "MapKillCounter", "__CN_Preserved_MapKillCounter", "UserPlugin" })
                                  .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
            string Marker(string name) => Path.Combine(temp.FullName, "Plugins", name, "config", "marker.txt");
            foreach (var name in preserve.Concat(allowed))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Marker(name))!);
                File.WriteAllText(Marker(name), name);
            }
            for (int pass = 0; pass < 2; pass++)
            {
                Invoke(cleanup, null, "Apply", temp.FullName);
                foreach (var name in preserve) Equal(name, File.ReadAllText(Marker(name)), "preserve " + name);
                foreach (var name in allowed)
                    Require(!Directory.Exists(Path.Combine(temp.FullName, "Plugins", name)), "Obsolete plugin survived: " + name);
            }
        }
        finally { temp.Delete(recursive: true); }
    }

    static void VerifyForm(Assembly assembly, string root, Catalog catalog, string? preview)
    {
        var type = assembly.GetType("Launcher.UpdateForm", true)!;
        object Create(string name) => Activator.CreateInstance(assembly.GetType(name, true)!, true)!;
        static void Set(object o, string key, object value) => o.GetType().GetProperty(key, All)!.SetValue(o, value);
        using var form = (Form)Activator.CreateInstance(type, All, null, [root, Path.Combine(root, "GameHelper.exe")], null)!;
        void Field(string name, object value) => type.GetField(name, All)!.SetValue(form, value);
        Control Widget(string name) => (Control)type.GetField(name, All)!.GetValue(form)!;
        string Text(string name) => Widget(name).Text;
        void ShowState(string method, params object?[] args) => Invoke(type, form, method, args);
        void Switch() => ShowState("OnLanguageToggle", null, EventArgs.Empty);
        void Check(string name, string en) => Equal(catalog.ui[en], Text(name), name);
        void Contains(string name, string part) => Require(Text(name).Contains(part), $"{name}: expected {part} in {Text(name)}");
        Equal("English", Text("languageButton"), "initial language button");
        Check("primaryButton", "OK");
        Check("secondaryButton", "Cancel");
        Check("subtitleLabel", "Checking for updates...");
        Check("tabCurrentRelease", "This update");
        Check("tabAllReleases", "All releases");
        ShowState("ShowChecking");
        Check("statusLabel", "Checking for updates on GitHub...");
        Switch();
        Equal("Deutsch", Text("languageButton"), "English language button");
        Equal("Cancel", Text("secondaryButton"), "English checking");
        Switch();
        Equal("简体中文", Text("languageButton"), "German language button");
        Equal("Abbrechen", Text("secondaryButton"), "German checking");
        Switch();
        Contains("subtitleLabel", "已安装 v");
        Check("primaryButton", "OK");
        var offer = Create("Launcher.UpdateOffer");
        Set(offer, "CurrentVersion", "1.2.3");
        Set(offer, "RemoteVersion", "1.3.0");
        Set(offer, "Changelog", new[] { "Gordin Sync", "Version 1.3.0 release || Version 1.3.0" });
        Set(offer, "FilesToDownload", Array.CreateInstance(assembly.GetType("Launcher.UpdateFileEntry", true)!, 43));
        Field("currentOffer", offer);
        ShowState("ShowPrompt", offer);
        Contains("titleLabel", "原版 v1.3.0");
        Contains("subtitleLabel", "43 个文件");
        Contains("currentReleaseBox", "同步 Gordin");
        Contains("currentReleaseBox", "发布 v1.3.0");
        Contains("primaryButton", "更新原版至 v1.3.0");
        Check("secondaryButton", "Start without update");
        Check("statusLabel", "Release notes:");
        Set(offer, "ZipPackage", Create("Shared.UpdateSecurity.UpdateZipPackage+PackageInfo"));
        ShowState("ShowPrompt", offer);
        Contains("subtitleLabel", "完整包");
        Switch();
        Equal("Update v1.3.0 available", Text("titleLabel"), "English update");
        Switch();
        Equal("Update v1.3.0 verfuegbar", Text("titleLabel"), "German update");
        Switch();
        Contains("subtitleLabel", "完整包");
        if (preview != null)
        {
            // Parent the form to an off-screen control. Disconnect the only Load
            // subscription before creating handles so no update check can start.
            form.Load -= (EventHandler)type.GetMethod("OnFormLoad", All)!.CreateDelegate(typeof(EventHandler), form);
            form.TopLevel = false;
            form.FormBorderStyle = FormBorderStyle.None;
            using var panel = new Panel { Size = form.ClientSize };
            panel.Controls.Add(form);
            form.Visible = true;
            panel.CreateControl();
            form.PerformLayout();
            using var image = new Bitmap(form.Width, form.Height);
            form.DrawToBitmap(image, new Rectangle(Point.Empty, form.Size));
            image.Save(preview, System.Drawing.Imaging.ImageFormat.Png);
            panel.Controls.Remove(form);
        }
        var notice = Create("Shared.UpdateSecurity.UpdateMigrationNotice+Info");
        Set(notice, "ManualInstallVersion", "2.1.0");
        Set(notice, "MessageEn", "Notice #34");
        Set(notice, "MessageDe", "Hinweis #34");
        Set(offer, "MigrationNotice", notice);
        Field("currentMigration", notice);
        var row = Create("Launcher.ReleaseHistoryEntry");
        Set(row, "Version", "1.3.0");
        Set(row, "Changelog", new[] { "Gordin Sync || Deutsch" });
        var history = Array.CreateInstance(row.GetType(), 1);
        history.SetValue(row, 0);
        Field("releaseHistory", history);
        ShowState("ShowPrompt", offer);
        Contains("currentReleaseBox", "需要手动安装 v2.1.0");
        Contains("currentReleaseBox", "Notice #34");
        Switch(); Switch(); Switch();
        Contains("currentReleaseBox", "Notice #34");
        Contains("historyBox", "同步 Gordin");
        ShowState("ShowMigrationNotice", notice);
        Contains("titleLabel", "需要手动更新到 v2.1.0");
        Contains("subtitleLabel", "无法自动更新");
        Set(notice, "MaxAutoUpdateVersion", "1.9.4");
        ShowState("ShowMigrationNotice", notice);
        Contains("subtitleLabel", "仅支持到 v1.9.4");
        Contains("subtitleLabel", "v2.1.0");
        Check("primaryButton", "Continue");
        Check("secondaryButton", "Open download page");
        ShowState("ShowPrompt", offer);
        Contains("currentReleaseBox", "仅支持到 v1.9.4");
        var progress = Create("Launcher.DownloadProgress");
        Set(progress, "CompletedFiles", 3);
        Set(progress, "TotalFiles", 12);
        Set(progress, "CurrentFile", @"Plugins\地图\测试.dll");
        var method = type.GetMethods(All).Single(m => m.Name.StartsWith("<ShowDownloadAsync>b__")
            && m.GetParameters().Length == 1 && m.GetParameters()[0].ParameterType == progress.GetType());
        Field("phase", Enum.Parse(assembly.GetType("Launcher.UpdateFormPhase", true)!, "Downloading"));
        ShowState("RefreshLocalizedUi");
        Check("titleLabel", "Downloading update");
        method.Invoke(form, [progress]);
        Contains("statusLabel", "正在下载（4/12）");
        Contains("statusLabel", @"Plugins\地图\测试.dll");
        Set(progress, "CurrentFile", "");
        method.Invoke(form, [progress]);
        Check("statusLabel", "Download complete.");
        ShowState("ShowReadyToRestart", offer);
        Check("titleLabel", "Update ready");
        Contains("subtitleLabel", "已下载原版 v1.3.0");
        Check("primaryButton", "Restart and install");
        Check("secondaryButton", "Later");
        Check("statusLabel", "Release notes:");
        Contains("currentReleaseBox", "仅支持到 v1.9.4");
        Contains("currentReleaseBox", "Notice #34");
        Contains("currentReleaseBox", "发布 v1.3.0");
        Switch();
        Contains("currentReleaseBox", "IMPORTANT: Auto-update stops at v1.9.4");
        Contains("currentReleaseBox", "Notice #34");
        Switch();
        Contains("currentReleaseBox", "WICHTIG: Auto-Update bis v1.9.4");
        Contains("currentReleaseBox", "Hinweis #34");
        Switch();
        Contains("currentReleaseBox", "仅支持到 v1.9.4");
        Contains("currentReleaseBox", "Notice #34");
        Set(notice, "MaxAutoUpdateVersion", "");
        ShowState("ShowReadyToRestart", offer);
        Contains("currentReleaseBox", "需要手动安装 v2.1.0");
        Set(offer, "MigrationNotice", null!);
        ShowState("ShowReadyToRestart", offer);
        Equal("• 同步 Gordin 的更新", Text("currentReleaseBox"), "normal history after clearing the notice");
        ShowState("ShowError", "HTTP 503\r\nService unavailable $0");
        Contains("errorBox", "HTTP 503");
        Switch();
        Equal("Update unavailable", Text("titleLabel"), "English error");
        Switch();
        Equal("Update nicht moeglich", Text("titleLabel"), "German error");
        Switch();
        Check("titleLabel", "Update unavailable");
        Check("statusLabel", "Details:");
        Check("primaryButton", "Start without update");
        Check("secondaryButton", "Exit");
        Contains("errorBox", "Service unavailable $0");
    }
}
