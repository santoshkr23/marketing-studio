import React from 'react';
import {AbsoluteFill, Audio, Composition, OffthreadVideo, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

function Campaign({title, cta, locale, portrait, cues, brand, accent, destination, graphic}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const time = frame / fps;
  const cue = cues.find(({start, end}) => start <= time && time < end);
  const opacity = cue ? interpolate(time - cue.start, [0, 0.18], [0, 1], {extrapolateRight: 'clamp'}) : 0;
  return (
    <AbsoluteFill lang={locale} style={{
      background: 'radial-gradient(ellipse at 20% 15%, #32225c, #151122 66%)',
      color: '#fff', padding: portrait ? '102px 54px 100px' : '65px 74px',
      fontFamily: 'Noto Sans, sans-serif', display: 'flex', flexDirection: 'column', gap: 28,
    }}>
      <Audio src={staticFile('voice.wav')} />
      <div style={{fontWeight: 800, fontSize: 34, letterSpacing: 1, color: accent}}>◈ {brand}</div>
      <div style={{display: 'flex', flexDirection: portrait ? 'column' : 'row', gap: 38, flex: 1, minHeight: 0}}>
        <div style={{display: 'flex', flexDirection: 'column', gap: 30, width: portrait ? '100%' : 460, justifyContent: portrait ? 'flex-start' : 'center'}}>
          <div dir="auto" style={{fontSize: portrait ? 62 : 57, lineHeight: 1.09, fontWeight: 900, overflowWrap: 'anywhere'}}>{title}</div>
          {!portrait && <div dir="auto" style={{fontSize: 36, lineHeight: 1.22, minHeight: 146, color: '#f0eaff', opacity}}>{cue?.text}</div>}
        </div>
        <div style={{flex: 1, minHeight: 0, border: '5px solid #685186', borderRadius: 28, overflow: 'hidden', background: '#231b35'}}>
          {graphic ? <div style={{display: 'grid', placeItems: 'center', height: '100%', fontSize: 200, color: accent, background: 'radial-gradient(ellipse, #49356d, #231b35)'}}>◈</div> : <OffthreadVideo muted src={staticFile('demo.mp4')} style={{width: '100%', height: '100%', objectFit: 'contain'}} />}
        </div>
        {portrait && <div dir="auto" style={{height: 285, display: 'grid', placeItems: 'center', textAlign: 'center', fontSize: 48, fontWeight: 700, lineHeight: 1.2, color: '#f0eaff', opacity}}>{cue?.text}</div>}
      </div>
      <div dir="auto" style={{background: accent, color: '#22113f', fontWeight: 800, fontSize: 30, borderRadius: 20, padding: '22px 28px', alignSelf: 'center', textAlign: 'center'}}>{cta}{destination && ` · ${destination}`}</div>
    </AbsoluteFill>
  );
}

registerRoot(() => <Composition id="Campaign" component={Campaign} fps={30}
  width={1080} height={1920} durationInFrames={30}
  defaultProps={{title: 'PDFTool4U', cta: '', locale: 'en', portrait: true, cues: [], duration: 1, brand: 'PDFTool4U', accent: '#d9baf7', graphic: false, destination: ''}}
  calculateMetadata={({props}) => ({
    width: props.portrait ? 1080 : 1920,
    height: props.portrait ? 1920 : 1080,
    durationInFrames: Math.ceil(props.duration * 30),
  })} />);
