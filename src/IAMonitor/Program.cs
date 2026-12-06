using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.Json.Nodes;

using var mtx = new Mutex(true, "IAMonitor.single", out var first);
if (!first) return;
AppDomain.CurrentDomain.UnhandledException += (_, e) => File.AppendAllText(Path.Combine(AppContext.BaseDirectory, "error.log"), e.ExceptionObject + "\n");

const string Url = "http://127.0.0.1:5150";
const int PollMs = 1000;
var strataUrl = Environment.GetEnvironmentVariable("IA_MONITOR_STRATA_URL") ?? "http://127.0.0.1:8080";
var http = new HttpClient { Timeout = TimeSpan.FromMilliseconds(1500) };

// Estado do coletor: último snapshot bom + flags online/stale + sticky do prefill.
JsonNode? data = null;
bool online = false, stale = false;
double? lastPrefill = null;

_ = Task.Run(async () =>
{
    var t = new PeriodicTimer(TimeSpan.FromMilliseconds(PollMs));
    while (await t.WaitForNextTickAsync())
    {
        try
        {
            var json = await http.GetStringAsync(strataUrl + "/metrics");
            var node = JsonNode.Parse(json);
            if (node?["engine"] == null) { online = false; stale = data != null; continue; }   // não parece Strata
            var live = node["live"];
            if (live != null)
            {
                // Sticky: prefill só existe com requisição em andamento; mantém o último valor lido.
                var pf = live["prefill_tok_s_mean"]?.GetValue<double?>();
                if (pf != null) lastPrefill = pf;
                if (lastPrefill != null) live["prefill_tok_s_mean"] = lastPrefill.Value;
            }
            data = node; online = true; stale = false;
        }
        catch { online = false; stale = data != null; }
    }
});

var builder = WebApplication.CreateSlimBuilder();
builder.WebHost.UseUrls(Url);
var web = builder.Build();
web.MapGet("/", (HttpContext c) => { c.Response.Headers.CacheControl = "no-store"; var id = c.Request.Query["tema"].ToString(); return Results.Text(Temas.Html(id == "" ? Temas.Current : id), "text/html; charset=utf-8"); });
web.MapGet("/api/metrics", () => Results.Json(new { online, stale, data }));
web.MapPost("/api/tema", async (HttpContext c) =>
{
    TemaBody? b;
    try { b = await c.Request.ReadFromJsonAsync<TemaBody>(); }
    catch { return Results.Json(new { ok = false }, statusCode: 400); }
    if (b?.Id != null) Temas.Set(b.Id);
    return Results.Json(new { ok = true });
});
web.Start();
var ui = new Thread(() => { Application.SetHighDpiMode(HighDpiMode.PerMonitorV2); Application.EnableVisualStyles(); Application.Run(new DashForm(Url)); });
ui.SetApartmentState(ApartmentState.STA); ui.Start(); ui.Join();
web.StopAsync().Wait();

record TemaBody(string Id);

class DashForm : Form
{
    readonly WebView2 wv = new() { Dock = DockStyle.Fill };
    static System.Drawing.Icon LoadIcon(int size) { using var r = typeof(DashForm).Assembly.GetManifestResourceStream("iamonitor.ico")!; return new System.Drawing.Icon(r, size, size); }
    static string Ver => typeof(DashForm).Assembly.GetName().Version!.ToString(3);
    const string TaskName = "IA-Monitor";
    static int Schtasks(string args)
    {
        try { using var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("schtasks.exe", args) { CreateNoWindow = true, UseShellExecute = false }); p!.WaitForExit(15000); return p.ExitCode; }
        catch { return -1; }
    }
    static bool AutostartOn() => Schtasks($"/Query /TN {TaskName}") == 0;
    // O app já roda como administrador, então pode criar/remover a tarefa agendada (logon, privilégio máximo, sem UAC).
    static bool AutostartSet(bool on)
    {
        if (!on) return Schtasks($"/Delete /TN {TaskName} /F") == 0;
        string E(string v) => System.Security.SecurityElement.Escape(v)!;
        var exe = Environment.ProcessPath!; var user = Environment.UserDomainName + "\\" + Environment.UserName;
        var xml = $"""
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>IA-Monitor - dashboard Strata do monitor ZeroMOD</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{E(user)}</UserId><Delay>PT10S</Delay></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{E(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><ExecutionTimeLimit>PT0S</ExecutionTimeLimit><StartWhenAvailable>true</StartWhenAvailable><Enabled>true</Enabled></Settings>
  <Actions Context="Author"><Exec><Command>{E(exe)}</Command><WorkingDirectory>{E(Path.GetDirectoryName(exe)!)}</WorkingDirectory></Exec></Actions>
</Task>
""";
        var f = Path.Combine(Path.GetTempPath(), "iamonitor-task.xml");
        try { File.WriteAllText(f, xml, System.Text.Encoding.Unicode); return Schtasks($"/Create /TN {TaskName} /XML \"{f}\" /F") == 0; }
        finally { try { File.Delete(f); } catch { } }
    }
    readonly NotifyIcon tray = new() { Icon = LoadIcon(System.Windows.Forms.SystemInformation.SmallIconSize.Width), Text = "IA-Monitor v" + Ver, Visible = true };
    public DashForm(string url)
    {
        Icon = LoadIcon(32); FormBorderStyle = FormBorderStyle.None; StartPosition = FormStartPosition.Manual; ShowInTaskbar = false; BackColor = System.Drawing.Color.Black;
        Controls.Add(wv);
        var m = new ContextMenuStrip();
        var title = new ToolStripLabel("IA-Monitor v" + Ver) { Font = new Font(m.Font, FontStyle.Bold) };
        var auto = new ToolStripMenuItem("Iniciar com Windows");
        auto.Click += (_, _) =>
        {
            var want = !AutostartOn();
            if (!AutostartSet(want)) tray.ShowBalloonTip(4000, "IA-Monitor", "Não foi possível alterar o início com o Windows.", ToolTipIcon.Warning);
            auto.Checked = AutostartOn();
        };
        var temaMenu = new ToolStripMenuItem("Temas");
        m.Opening += (_, _) =>
        {
            auto.Checked = AutostartOn();
            temaMenu.DropDownItems.Clear();
            foreach (var (id, name) in Temas.List())
            {
                var it = new ToolStripMenuItem(name) { Checked = id == Temas.Current };
                it.Click += (_, _) => { Temas.Set(id); wv.CoreWebView2?.Reload(); };
                temaMenu.DropDownItems.Add(it);
            }
        };
        m.Items.AddRange(new ToolStripItem[] {
            title, new ToolStripSeparator(), auto, temaMenu,
            new ToolStripMenuItem("Recarregar", null, (_, _) => wv.CoreWebView2?.Reload()),
            new ToolStripMenuItem("Sair", null, (_, _) => { tray.Visible = false; Application.Exit(); }) });
        tray.ContextMenuStrip = m;
        Load += async (_, _) =>
        {
            Place();
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "IA-Monitor", "wv2"));
            await wv.EnsureCoreWebView2Async(env);
            var st = wv.CoreWebView2.Settings; st.AreDefaultContextMenusEnabled = false; st.IsZoomControlEnabled = false; st.IsStatusBarEnabled = false; st.AreBrowserAcceleratorKeysEnabled = false;
            wv.Source = new Uri(url);
        };
        var t = new System.Windows.Forms.Timer { Interval = 5000 }; t.Tick += (_, _) => Place(); t.Start();
    }
    // Encaixa a janela no monitor 1920x480; se ele não estiver ligado, esconde (não aparece no monitor principal).
    void Place()
    {
        var s = Screen.AllScreens.FirstOrDefault(x => x.Bounds.Width == 1920 && x.Bounds.Height == 480);
        if (s == null) { if (Visible) Hide(); return; }
        if (!Visible) Show();
        if (Bounds != s.Bounds) Bounds = s.Bounds;
    }
}

// Temas: arquivos .html embutidos (src/IAMonitor/temas) + qualquer .html na pasta "temas" ao lado do exe (esta tem prioridade).
static class Temas
{
    const string Default = "escuro";
    static readonly string Dir = Path.Combine(AppContext.BaseDirectory, "temas");
    static readonly string Cfg = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "IA-Monitor", "tema.txt");
    public static string Current = Load();
    static string Load() { try { var s = File.ReadAllText(Cfg).Trim(); if (List().Any(x => x.id == s)) return s; } catch { } return Default; }
    public static void Set(string id) { Current = id; try { Directory.CreateDirectory(Path.GetDirectoryName(Cfg)!); File.WriteAllText(Cfg, id); } catch { } }
    static string? Read(string id)
    {
        if (!Regex.IsMatch(id, "^[a-z0-9-]+$")) return null;
        var f = Path.Combine(Dir, id + ".html");
        if (File.Exists(f)) return File.ReadAllText(f);
        using var r = typeof(Temas).Assembly.GetManifestResourceStream("tema." + id);
        return r == null ? null : new StreamReader(r).ReadToEnd();
    }
    public static string Html(string id) => Read(id) ?? Read(Default) ?? "<h1>Tema não encontrado</h1>";
    public static List<(string id, string name)> List()
    {
        var ids = typeof(Temas).Assembly.GetManifestResourceNames().Where(n => n.StartsWith("tema.")).Select(n => n[5..]).ToList();
        if (Directory.Exists(Dir)) ids.AddRange(Directory.GetFiles(Dir, "*.html").Select(x => Path.GetFileNameWithoutExtension(x)));
        return ids.Where(i => Regex.IsMatch(i, "^[a-z0-9-]+$")).Distinct().OrderBy(i => i).Select(i => (i, Name(i))).ToList();
    }
    static string Name(string id) { var m = Regex.Match(Read(id) ?? "", "name=\"tema-nome\" content=\"([^\"]+)\""); return m.Success ? m.Groups[1].Value : id; }
}