#include "AribTranscoder.h"
#include <algorithm>
#include <cerrno>
#include <cstring>
#include <stdexcept>
extern "C" {
#include <libavutil/opt.h>
#include <libavutil/intreadwrite.h>
}

AribTranscoder::AribTranscoder(const AVCodecParameters* parameters, int width, int height)
{
  const AVCodec* decoder = avcodec_find_decoder_by_name("libaribcaption");
  const AVCodec* encoder = avcodec_find_encoder(AV_CODEC_ID_DVB_SUBTITLE);
  if (!decoder || !encoder)
    throw std::runtime_error("ARIB/DVB subtitle codecs are unavailable");
  m_decoder = avcodec_alloc_context3(decoder);
  m_encoder = avcodec_alloc_context3(encoder);
  if (!m_decoder || !m_encoder)
  {
    avcodec_free_context(&m_decoder);
    avcodec_free_context(&m_encoder);
    throw std::runtime_error("Could not allocate subtitle codec contexts");
  }
  if (parameters)
    avcodec_parameters_to_context(m_decoder, parameters);
  if (m_decoder->profile == FF_PROFILE_UNKNOWN)
    m_decoder->profile = FF_PROFILE_ARIB_PROFILE_A;
  m_decoder->pkt_timebase = AVRational{1, 90000};
  av_opt_set(m_decoder->priv_data, "sub_type", "bitmap", 0);
  av_opt_set(m_decoder->priv_data, "font",
             "Noto Sans CJK JP,Noto Serif CJK JP,sans-serif,serif,monospace", 0);
  av_opt_set(m_decoder->priv_data, "canvas_size", "1920x1080", 0);
  m_encoder->width = width;
  m_encoder->height = height;
  m_encoder->time_base = AVRational{1, 1000};
  if (avcodec_open2(m_decoder, decoder, nullptr) < 0 ||
      avcodec_open2(m_encoder, encoder, nullptr) < 0)
  {
    avcodec_free_context(&m_decoder);
    avcodec_free_context(&m_encoder);
    throw std::runtime_error("Could not open subtitle codecs");
  }
  m_buffer.resize(8 * 1024 * 1024);
}

AribTranscoder::~AribTranscoder()
{
  avcodec_free_context(&m_decoder);
  avcodec_free_context(&m_encoder);
}

void AribTranscoder::Flush()
{
  avcodec_flush_buffers(m_decoder);
}

int AribTranscoder::Convert(const AVPacket& input, AVRational timeBase, AVPacket& output)
{
  m_decoder->pkt_timebase = timeBase;
  AVSubtitle subtitle{};
  int got = 0;
  int result = avcodec_decode_subtitle2(m_decoder, &subtitle, &got, &input);
  if (result < 0 || !got)
  {
    avsubtitle_free(&subtitle);
    return result < 0 ? result : 0;
  }
  if (subtitle.format != 0)
  {
    avsubtitle_free(&subtitle);
    return AVERROR_INVALIDDATA;
  }
  // Broadcast video may use 1440x1080 anamorphic pixels while ARIB uses a
  // 1920x1080 display plane. Match the encoded video canvas before muxing,
  // so Jellyfin scales the whole caption plane instead of cropping it.
  if (m_encoder->width != 1920 || m_encoder->height != 1080)
  {
    for (unsigned i=0;i<subtitle.num_rects;i++)
    {
      AVSubtitleRect* r=subtitle.rects[i];
      if (!r->data[0] || r->w<=0 || r->h<=0) continue;
      int x=r->x*m_encoder->width/1920, y=r->y*m_encoder->height/1080;
      int w=std::max(1,(r->x+r->w)*m_encoder->width/1920-x);
      int h=std::max(1,(r->y+r->h)*m_encoder->height/1080-y);
      auto* pixels=(uint8_t*)av_malloc(static_cast<size_t>(w)*h);
      if(!pixels){avsubtitle_free(&subtitle);return AVERROR(ENOMEM);}
      for(int row=0;row<h;row++)for(int col=0;col<w;col++)
        pixels[row*w+col]=r->data[0][(row*r->h/h)*r->linesize[0]+col*r->w/w];
      av_freep(&r->data[0]);r->data[0]=pixels;r->linesize[0]=w;
      r->x=x;r->y=y;r->w=w;r->h=h;
    }
  }
  int length = avcodec_encode_subtitle(m_encoder, m_buffer.data(),
                                      static_cast<int>(m_buffer.size()), &subtitle);
  if (length <= 0)
  {
    avsubtitle_free(&subtitle);
    return length < 0 ? length : AVERROR_INVALIDDATA;
  }
  // FFmpeg's DVB encoder hardcodes a 30-second page timeout. Carry ARIB's
  // finite duration (rounded up to DVB's second resolution), and use DVB's
  // maximum timeout for indefinite captions. Explicit ARIB CS packets are
  // still encoded immediately as empty page compositions.
  uint32_t duration = subtitle.end_display_time;
  uint32_t seconds = duration == UINT32_MAX ? 255 :
      std::max<uint32_t>(1, std::min<uint32_t>(255, (duration + 999) / 1000));
  for (int pos = 0; pos + 6 <= length && m_buffer[pos] == 0x0f;)
  {
    int size = AV_RB16(m_buffer.data() + pos + 4);
    if (pos + 6 + size > length)
      break;
    if (m_buffer[pos + 1] == 0x10 && size >= 2)
      m_buffer[pos + 6] = static_cast<uint8_t>(seconds);
    pos += size + 6;
  }
  result = av_new_packet(&output, length);
  if (result >= 0)
  {
    std::memcpy(output.data, m_buffer.data(), length);
    result = av_packet_copy_props(&output, &input);
    output.stream_index = input.stream_index;
  }
  if (result >= 0)
  {
    // ARIB wait/TIME commands may shift a caption within its PES packet.
    if (subtitle.pts != AV_NOPTS_VALUE)
      output.pts = av_rescale_q(subtitle.pts, AVRational{1, AV_TIME_BASE}, timeBase);
    if (subtitle.start_display_time && output.pts != AV_NOPTS_VALUE)
      output.pts += av_rescale_q(subtitle.start_display_time, AVRational{1,1000}, timeBase);
    output.dts = output.pts;
  }
  avsubtitle_free(&subtitle);
  return result < 0 ? result : 1;
}
