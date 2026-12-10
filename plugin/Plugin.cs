using System.Diagnostics;
using System.Reflection;
using System.Text.Json;
using Jellyfin.Api.Models.MediaInfoDtos;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.LiveTv;
using MediaBrowser.Controller.MediaEncoding;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Controller.Providers;
using MediaBrowser.Model.Dlna;
using MediaBrowser.Model.Dto;
using MediaBrowser.Model.Entities;
using MediaBrowser.Model.IO;
using MediaBrowser.Model.MediaInfo;
using MediaBrowser.Model.Plugins;
using MediaBrowser.Model.Serialization;
using MediaBrowser.Model.Tasks;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Filters;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
namespace Jellyfin.Plugin.Arib;

public sealed class Configuration : BasePluginConfiguration
{
    public bool LiveEnabled { get; set; } = false;
    public bool RecordingExtractionEnabled { get; set; } = false;
    public string BridgeUrl { get; set; } = "http://127.0.0.1:40777";
    public string RecordingRoot { get; set; } = "/media/recordings";
    public int MaximumFilesPerRun { get; set; } = 4;
    public ChannelBinding[] ChannelMappings { get; set; } = [];
    [System.Xml.Serialization.XmlIgnore, System.Text.Json.Serialization.JsonIgnore]
    public Dictionary<string,long> Channels => ChannelMappings.ToDictionary(c=>c.ItemId,c=>c.ServiceId);
}
public sealed class ChannelBinding { public string ItemId{get;set;}=""; public long ServiceId{get;set;} }
public sealed class Plugin : BasePlugin<Configuration>,IHasWebPages
{
    public static Plugin Instance { get; private set; } = null!;
    public Plugin(IServerApplicationPaths paths, IXmlSerializer xml):base(paths,xml){Instance=this;}
    public override string Name => "ARIB Subtitles";
    public override string Description => "ライブの ARIB 字幕を表示し、録画から日本語 SRT/ASS 字幕を抽出します。";
    public override Guid Id => Guid.Parse("a7041b58-120e-459f-ad54-f9e63708c70b");
    public IEnumerable<PluginPageInfo> GetPages()=>[new(){Name="arib-subtitles",EmbeddedResourcePath="Jellyfin.Plugin.Arib.config.html"}];
    public static string NativeFfmpeg => Path.Combine(Path.GetDirectoryName(typeof(Plugin).Assembly.Location)!,"native","ffmpeg-arib");
}
public sealed class Registration : IPluginServiceRegistrator
{
    public void RegisterServices(IServiceCollection services,IServerApplicationHost host)
    {
        services.AddSingleton<BridgeConnection>();services.AddScoped<PlaybackFilter>();
        services.Configure<MvcOptions>(o=>o.Filters.AddService<PlaybackFilter>());
    }
}
public sealed class BridgeConnection
{
    readonly HttpClient client=new(){Timeout=TimeSpan.FromSeconds(2)};
    DateTime checkedAt;bool healthy;
    public async Task<bool> IsHealthy(CancellationToken ct)
    {
        if(DateTime.UtcNow-checkedAt<TimeSpan.FromSeconds(5))return healthy;
        try{using var r=await client.GetAsync(Plugin.Instance.Configuration.BridgeUrl+"/health",ct);healthy=r.IsSuccessStatusCode;}
        catch(HttpRequestException){healthy=false;}catch(TaskCanceledException){healthy=false;}
        checkedAt=DateTime.UtcNow;return healthy;
    }
}
// Only chooses the plugin's normal IMediaSourceProvider. Jellyfin still does
// authentication, permissions, stream opening and device compatibility checks.
public sealed class PlaybackFilter(ILibraryManager library,BridgeConnection bridge,ILogger<PlaybackFilter> log) : IAsyncActionFilter
{
    public async Task OnActionExecutionAsync(ActionExecutingContext c,ActionExecutionDelegate next)
    {
        if(c.HttpContext.Request.Method=="POST" && c.HttpContext.Request.Path.Value?.EndsWith("/PlaybackInfo",StringComparison.OrdinalIgnoreCase)==true
            && c.ActionArguments.TryGetValue("itemId",out var value) && value is Guid id
            && Plugin.Instance.Configuration.LiveEnabled && Plugin.Instance.Configuration.Channels.ContainsKey(id.ToString("N"))
            && library.GetItemById(id) is LiveTvChannel)
        {
            c.ActionArguments.TryGetValue("playbackInfoDto",out var dtoValue);
            c.ActionArguments.TryGetValue("liveStreamId",out var liveValue);
            var dto=dtoValue as PlaybackInfoDto;
            var liveId=liveValue as string ?? dto?.LiveStreamId;
            if(string.IsNullOrEmpty(liveId) && await bridge.IsHealthy(c.HttpContext.RequestAborted))
            {
                c.ActionArguments["mediaSourceId"]=AribSourceProvider.SourceId(id);
                log.LogInformation("Selecting ARIB subtitle source for channel {ChannelId}",id);
            }
        }
        await next();
    }
}
public sealed class AribSourceProvider(ILibraryManager library,IMediaEncoder encoder) : IMediaSourceProvider
{
    public static string SourceId(Guid id)=>Convert.ToHexString(System.Security.Cryptography.MD5.HashData(System.Text.Encoding.UTF8.GetBytes("ARIB:"+id.ToString("N")))).ToLowerInvariant();
    static MediaSourceInfo Source(Guid id,long sid)=>new(){
        Id=SourceId(id),Name="ARIB 字幕（元の映像・音声）",Path=Plugin.Instance.Configuration.BridgeUrl+"/live/"+sid+".ts",
        Protocol=MediaProtocol.Http,Container="ts",Formats=["mpegts"],Type=MediaSourceType.Default,
        IsInfiniteStream=true,IsRemote=false,RequiresOpening=true,RequiresClosing=true,
        OpenToken=id.ToString("N"),SupportsDirectPlay=false,SupportsDirectStream=true,SupportsTranscoding=true,
        SupportsProbing=false,BufferMs=1500,AnalyzeDurationMs=1500,
        MediaStreams=[new(){Index=-1,Type=MediaStreamType.Video,IsInterlaced=true},new(){Index=-1,Type=MediaStreamType.Audio}]
    };
    public Task<IEnumerable<MediaSourceInfo>> GetMediaSources(BaseItem item,CancellationToken ct)
    {
        var cfg=Plugin.Instance.Configuration;
        if(cfg.LiveEnabled && item is LiveTvChannel && cfg.Channels.TryGetValue(item.Id.ToString("N"),out var sid))
            return Task.FromResult<IEnumerable<MediaSourceInfo>>([Source(item.Id,sid)]);
        return Task.FromResult(Enumerable.Empty<MediaSourceInfo>());
    }
    public async Task<ILiveStream> OpenMediaSource(string token,List<ILiveStream> current,CancellationToken ct)
    {
        if(!Guid.TryParse(token,out var id) || library.GetItemById(id) is not LiveTvChannel
            || !Plugin.Instance.Configuration.LiveEnabled || !Plugin.Instance.Configuration.Channels.TryGetValue(id.ToString("N"),out var sid))
            throw new ArgumentException("Unknown ARIB channel");
        var source=Source(id,sid);
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(ct);timeout.CancelAfter(TimeSpan.FromSeconds(30));
        var info=await encoder.GetMediaInfo(new(){MediaSource=source,MediaType=DlnaProfileType.Video,ExtractChapters=false},timeout.Token);
        source.MediaStreams=info.MediaStreams;source.Bitrate=info.Bitrate;source.Timestamp=info.Timestamp;
        foreach(var stream in source.MediaStreams.Where(s=>s.Type==MediaStreamType.Subtitle))
        {stream.Language="jpn";stream.Title="ARIB 日本語字幕";stream.Width=source.VideoStream?.Width;stream.Height=source.VideoStream?.Height;}
        foreach(var stream in source.MediaStreams.Where(s=>s.Type==MediaStreamType.Video))stream.BitRate??=8000000;
        source.InferTotalBitrate(true);
        source.RequiresOpening=false;source.LiveStreamId=Guid.NewGuid().ToString("N");source.RunTimeTicks=null;
        return new AribLiveStream(source);
    }
}
public sealed class AribLiveStream(MediaSourceInfo source) : ILiveStream
{
    public int ConsumerCount{get;set;}=1;
    public string OriginalStreamId{get;set;}=source.Id;
    public string TunerHostId=>"arib-bridge";
    public bool EnableStreamSharing=>false;
    public MediaSourceInfo MediaSource{get;set;}=source;
    public string UniqueId{get;}=Guid.NewGuid().ToString("N");
    public Task Open(CancellationToken ct)=>Task.CompletedTask;
    public Task Close()=>Task.CompletedTask;
    public Stream GetStream()=>throw new NotSupportedException("Use the HTTP media source");
    public void Dispose(){}
}
public sealed class RecordingTask(ILibraryManager library,IFileSystem fs,IServerApplicationPaths paths,ILogger<RecordingTask> log) : IScheduledTask
{
    static readonly SemaphoreSlim Gate=new(1,1);
    public string Name=>"録画から ARIB 字幕を抽出";
    public string Key=>"ExtractAribRecordingSubtitles";
    public string Description=>"録画済み TS から日本語 SRT/ASS 字幕を抽出します。元の録画は変更しません。";
    public string Category=>"ARIB Subtitles";
    public IEnumerable<TaskTriggerInfo> GetDefaultTriggers()=>[new(){Type=TaskTriggerInfoType.IntervalTrigger,IntervalTicks=TimeSpan.FromHours(1).Ticks}];
    public async Task ExecuteAsync(IProgress<double> progress,CancellationToken ct)
    {
        var cfg=Plugin.Instance.Configuration;
        if(!cfg.RecordingExtractionEnabled || !Directory.Exists(cfg.RecordingRoot))return;
        await Gate.WaitAsync(ct);
        try{
            var stateDir=Path.Combine(paths.DataPath,"arib-subtitles");Directory.CreateDirectory(stateDir);
            var statePath=Path.Combine(stateDir,"extracted.json");
            var state=File.Exists(statePath)?JsonSerializer.Deserialize<Dictionary<string,string>>(await File.ReadAllTextAsync(statePath,ct))!:new();
            var files=Directory.EnumerateFiles(cfg.RecordingRoot,"*",SearchOption.AllDirectories)
                .Where(f=>new[]{".ts",".m2ts",".mts"}.Contains(Path.GetExtension(f).ToLowerInvariant()))
                .Where(f=>File.GetLastWriteTimeUtc(f)<DateTime.UtcNow-TimeSpan.FromMinutes(3))
                .OrderByDescending(File.GetLastWriteTimeUtc).ToArray();
            int done=0;
            foreach(var file in files){
                ct.ThrowIfCancellationRequested();var initial=new FileInfo(file);string signature=initial.Length+":"+initial.LastWriteTimeUtc.Ticks;
                var srt=Path.ChangeExtension(file,"jpn.arib.default.srt");var ass=Path.ChangeExtension(file,"jpn.arib.ass");
                if(state.GetValueOrDefault(file)==signature || File.Exists(srt))continue;
                if(done++>=Math.Clamp(cfg.MaximumFilesPerRun,1,100))break;
                var tmp=Path.Combine(stateDir,Guid.NewGuid().ToString("N"));
                try{
                    using var process=new Process{StartInfo=new(){FileName=Plugin.NativeFfmpeg,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,CreateNoWindow=true}};
                    foreach(var a in new[]{"-nostdin","-hide_banner","-loglevel","error","-threads","1","-fix_sub_duration","-sub_type","ass","-i",file,"-map","0:s:0","-vn","-an","-c:s","srt","-f","srt",tmp+".srt","-map","0:s:0","-vn","-an","-c:s","ass","-f","ass",tmp+".ass"})process.StartInfo.ArgumentList.Add(a);
                    process.Start();var errors=process.StandardError.ReadToEndAsync(ct);var output=process.StandardOutput.ReadToEndAsync(ct);
                    using var timeout=CancellationTokenSource.CreateLinkedTokenSource(ct);timeout.CancelAfter(TimeSpan.FromHours(2));
                    try{await process.WaitForExitAsync(timeout.Token);}catch{if(!process.HasExited)process.Kill(true);await process.WaitForExitAsync(CancellationToken.None);throw;}
                    var error=await errors;await output;
                    var final=new FileInfo(file);
                    if(final.Length!=initial.Length || final.LastWriteTimeUtc!=initial.LastWriteTimeUtc)continue;
                    if(process.ExitCode==0){
                        if(new FileInfo(tmp+".srt").Length>0){
                            var text=await File.ReadAllTextAsync(tmp+".srt",ct);
                            text=System.Text.RegularExpressions.Regex.Replace(text,@"</?(?:font|b|i|u)\b[^>]*>","",System.Text.RegularExpressions.RegexOptions.IgnoreCase);
                            text=System.Text.RegularExpressions.Regex.Replace(text,@"\{\\[^}]*\}","");
                            await File.WriteAllTextAsync(tmp+".srt",System.Net.WebUtility.HtmlDecode(text),ct);
                            File.Copy(tmp+".srt",srt,false);if(File.Exists(tmp+".ass") && !File.Exists(ass))File.Copy(tmp+".ass",ass,false);
                            var item=library.FindByPath(file,false);
                            if(item is not null)await item.RefreshMetadata(new MetadataRefreshOptions(new DirectoryService(fs)){EnableRemoteContentProbe=false},ct);
                            log.LogInformation("Extracted ARIB subtitles for {File}",file);
                        }
                        state[file]=signature;
                    }else if(error.Contains("matches no streams",StringComparison.OrdinalIgnoreCase) || error.Contains("Subtitle encoding currently only possible from text to text or bitmap to bitmap",StringComparison.OrdinalIgnoreCase))state[file]=signature;
                    else log.LogWarning("ARIB subtitle extraction failed for {File}: {Error}",file,error.Length>1000?error[..1000]:error);
                }finally{File.Delete(tmp+".srt");File.Delete(tmp+".ass");}
                await File.WriteAllTextAsync(statePath+".tmp",JsonSerializer.Serialize(state),ct);
                File.Move(statePath+".tmp",statePath,true);
                progress.Report(100.0*done/Math.Min(files.Length,Math.Max(1,cfg.MaximumFilesPerRun)));
            }
            progress.Report(100);
        }finally{Gate.Release();}
    }
}
