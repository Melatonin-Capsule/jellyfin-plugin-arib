#include "AribTranscoder.h"
#include <csignal>
#include <cstdio>
#include <memory>
#include <vector>
#include <stdexcept>
#include <string>
extern "C" {
#include <libavformat/avformat.h>
#include <libavutil/intreadwrite.h>
}
static volatile sig_atomic_t stopped=0;
static void stop(int){stopped=1;}
static int interrupted(void*){return stopped;}
static void check(int code,const char* operation){if(code<0){char s[AV_ERROR_MAX_STRING_SIZE];av_strerror(code,s,sizeof(s));throw std::runtime_error(std::string(operation)+": "+s);}}
int main(int argc,char** argv){
 if(argc!=3){std::fprintf(stderr,"Usage: arib-remux INPUT OUTPUT\n");return 2;}
 std::signal(SIGTERM,stop);std::signal(SIGINT,stop);std::signal(SIGPIPE,SIG_IGN);
 av_log_set_level(AV_LOG_WARNING);avformat_network_init();
 AVFormatContext *in=avformat_alloc_context(),*out=nullptr; AVPacket *pkt=av_packet_alloc();int result=1;
 try{
  in->interrupt_callback={interrupted,nullptr};in->probesize=4*1024*1024;in->max_analyze_duration=2*AV_TIME_BASE;in->flags|=AVFMT_FLAG_DISCARD_CORRUPT;
  AVDictionary* options=nullptr;av_dict_set(&options,"rw_timeout","15000000",0);
  check(avformat_open_input(&in,argv[1],nullptr,&options),"open input");av_dict_free(&options);
  check(avformat_find_stream_info(in,nullptr),"probe input");
  check(avformat_alloc_output_context2(&out,nullptr,"mpegts",argv[2]),"output context");
  out->interrupt_callback={interrupted,nullptr};out->max_delay=0;out->flags|=AVFMT_FLAG_FLUSH_PACKETS;
  std::vector<int> mapping(in->nb_streams,-1);std::vector<std::unique_ptr<AribTranscoder>> converters(in->nb_streams);
  int videos=0;int width=1920,height=1080;
  for(unsigned i=0;i<in->nb_streams;i++)if(in->streams[i]->codecpar->codec_type==AVMEDIA_TYPE_VIDEO){
   auto* v=in->streams[i]->codecpar;if(v->width>0 && v->height>0){width=v->width;height=v->height;}break;
  }
  for(unsigned i=0;i<in->nb_streams;i++){
   auto *src=in->streams[i];auto *par=src->codecpar;
   bool arib=par->codec_id==AV_CODEC_ID_ARIB_CAPTION;
   if(par->codec_type==AVMEDIA_TYPE_VIDEO){if(videos++)continue;}
   else if(par->codec_type!=AVMEDIA_TYPE_AUDIO && !arib)continue;
   AVStream* dst=avformat_new_stream(out,nullptr);if(!dst)throw std::runtime_error("allocate stream");mapping[i]=dst->index;
   check(avcodec_parameters_copy(dst->codecpar,par),"copy stream parameters");dst->codecpar->codec_tag=0;dst->time_base=src->time_base;
   av_dict_copy(&dst->metadata,src->metadata,0);
   if(arib){
    converters[i]=std::make_unique<AribTranscoder>(par,width,height);auto* d=dst->codecpar;
    d->codec_id=AV_CODEC_ID_DVB_SUBTITLE;d->codec_type=AVMEDIA_TYPE_SUBTITLE;d->width=width;d->height=height;
    av_freep(&d->extradata);d->extradata_size=4;d->extradata=(uint8_t*)av_mallocz(4+AV_INPUT_BUFFER_PADDING_SIZE);
    if(!d->extradata)throw std::runtime_error("subtitle parameters");d->extradata[1]=1;d->extradata[3]=1;
    av_dict_set(&dst->metadata,"language","jpn",0);av_dict_set(&dst->metadata,"title","ARIB Japanese",0);
   }
  }
  if(!videos)throw std::runtime_error("No video stream found");
  check(avio_open2(&out->pb,argv[2],AVIO_FLAG_WRITE,&out->interrupt_callback,nullptr),"open output");
  av_dict_set(&options,"mpegts_flags","resend_headers",0);av_dict_set(&options,"mpegts_copyts","1",0);
  check(avformat_write_header(out,&options),"write header");av_dict_free(&options);
  unsigned long captions=0, discarded=0;bool videoStarted=false;
  std::vector<int64_t> lastDts(out->nb_streams,AV_NOPTS_VALUE);
  while(!stopped && av_read_frame(in,pkt)>=0){
   int ix=pkt->stream_index;if(ix<0 || ix>=(int)mapping.size() || mapping[ix]<0){av_packet_unref(pkt);continue;}
   // Joining a broadcast may start in the middle of an AAC/PES frame. Never
   // feed that fragment to the muxer: it can otherwise abort the whole live
   // stream before the next clean frame/keyframe arrives.
   if((pkt->flags&AV_PKT_FLAG_CORRUPT) || (in->streams[ix]->codecpar->codec_id==AV_CODEC_ID_AAC &&
      (pkt->size<7 || pkt->data[0]!=0xff || (pkt->data[1]&0xf6)!=0xf0))){discarded++;av_packet_unref(pkt);continue;}
   if(in->streams[ix]->codecpar->codec_id==AV_CODEC_ID_AAC){
    int frameSize=((pkt->data[3]&3)<<11)|(pkt->data[4]<<3)|(pkt->data[5]>>5);
    if(frameSize<7 || frameSize>pkt->size){discarded++;av_packet_unref(pkt);continue;}
   }
   if(in->streams[ix]->codecpar->codec_type==AVMEDIA_TYPE_VIDEO && (pkt->flags&AV_PKT_FLAG_KEY))videoStarted=true;
   if(!videoStarted && !converters[ix]){discarded++;av_packet_unref(pkt);continue;}
   if(converters[ix]){
    AVPacket converted{};int got=converters[ix]->Convert(*pkt,in->streams[ix]->time_base,converted);av_packet_unref(pkt);
    if(got<0){std::fprintf(stderr,"ARIB decode error %d\n",got);continue;}
    if(!got)continue;
    if(!videoStarted){av_packet_unref(&converted);continue;}
    av_packet_move_ref(pkt,&converted);captions++;
   }
   av_packet_rescale_ts(pkt,in->streams[ix]->time_base,out->streams[mapping[ix]]->time_base);
   pkt->stream_index=mapping[ix];pkt->pos=-1;
   auto& previous=lastDts[pkt->stream_index];
   if(pkt->dts!=AV_NOPTS_VALUE && previous!=AV_NOPTS_VALUE && pkt->dts<=previous){discarded++;av_packet_unref(pkt);continue;}
   int64_t dts=pkt->dts;int code=av_write_frame(out,pkt);if(code>=0 && dts!=AV_NOPTS_VALUE)previous=dts;av_packet_unref(pkt);
   if(code==AVERROR(EPIPE)||code==AVERROR_EXIT)break;check(code,"mux packet");
  }
  av_write_trailer(out);std::fprintf(stderr,"ARIB bridge finished: %lu caption events; %lu incomplete/duplicate packets discarded; audio/video copied\n",captions,discarded);result=0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());}
 av_packet_free(&pkt);avformat_close_input(&in);if(out){if(out->pb)avio_closep(&out->pb);avformat_free_context(out);}return result;
}
