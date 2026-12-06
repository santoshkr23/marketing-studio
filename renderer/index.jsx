import React from 'react';
import {AbsoluteFill, Audio, Composition, OffthreadVideo, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

const STEPS = {
  en: ['Open the tool', 'Choose a JPG', 'Download your PDF'],
  es: ['Abre la herramienta', 'Elige una imagen', 'Descarga el PDF'],
  hi: ['टूल खोलें', 'तस्वीर चुनें', 'पीडीएफ डाउनलोड करें'],
};
const END_SECONDS = 1.6;

function Campaign({title, cta, locale, portrait, cues, brand, accent, destination, graphic, recipe, duration}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const time = frame / fps;
  const steps = STEPS[locale.split('-')[0]] || STEPS.en;
  const cueIndex = cues.findIndex(({start, end}) => start <= time && time < end);
  const cue = cues[cueIndex];
  const fade = cue ? interpolate(time - cue.start, [0, 0.12], [0.55, 1], {extrapolateRight: 'clamp'}) : 0;
  const outro = time >= duration;
  const progress = Math.min(time / duration, 1);
  const brandMark = <div style={{display: 'flex', alignItems: 'center', gap: 14,
    fontSize: 30, fontWeight: 800}}>
    <span aria-hidden="true" style={{width: 42, height: 42, background: accent, color: '#25183b',
      display: 'grid', placeItems: 'center', borderRadius: 12}}>◈</span>{brand}
  </div>;

  return (
    <AbsoluteFill lang={locale} style={{
      background: 'radial-gradient(ellipse at 72% 12%, #342756, #171326 65%)',
      color: '#f9f6ff', padding: portrait ? '90px 56px 145px' : '64px 74px',
      fontFamily: 'Noto Sans, sans-serif', display: 'flex', flexDirection: 'column', gap: 24,
    }}>
      <Audio src={staticFile('voice.wav')} />
      {brandMark}
      {outro ? <div style={{flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', textAlign: 'center', gap: 30}}>
        <div style={{width: 148, height: 148, borderRadius: 44, background: accent, color: '#25183b',
          display: 'grid', placeItems: 'center', fontSize: 75}} aria-hidden="true">↗</div>
        <div dir="auto" style={{fontSize: portrait ? 74 : 94, fontWeight: 900, lineHeight: 1.12}}>{cta}</div>
        <div style={{fontSize: 34, color: '#d6c9e9'}}>{destination || brand}</div>
      </div> : <>
        <div style={{height: 7, background: '#4d4067', borderRadius: 8, overflow: 'hidden'}}>
          <div style={{width: `${progress * 100}%`, height: '100%', background: accent}} />
        </div>
        <div style={{display: 'flex', flexDirection: portrait ? 'column' : 'row', flex: 1, minHeight: 0, gap: portrait ? 24 : 52}}>
          <div style={{display: 'flex', flexDirection: 'column', justifyContent: portrait ? 'flex-start' : 'center',
            width: portrait ? '100%' : 525, gap: 18}}>
            {recipe === 'jpg' && cueIndex >= 0 && <div style={{color: accent, fontSize: 25, fontWeight: 800}}>
              {steps[Math.min(cueIndex, steps.length - 1)]}
            </div>}
            <div dir="auto" style={{fontSize: portrait ? (title.length > 55 ? 49 : 61) : 69,
              lineHeight: 1.12, fontWeight: 900, overflowWrap: 'anywhere'}}>{title}</div>
            {!portrait && <div dir="auto" style={{fontSize: 38, minHeight: 126, lineHeight: 1.22,
              color: '#ebe2f7', opacity: fade}}>{cue?.text}</div>}
          </div>
          <div style={{flex: 1, minHeight: 0, border: '3px solid #776293', borderRadius: 24,
            overflow: 'hidden', background: '#201831', boxShadow: '0 24px 65px #100b20'}}>
            {graphic ? <div style={{display: 'grid', placeItems: 'center', height: '100%', fontSize: 200,
              color: accent, background: 'radial-gradient(ellipse, #49356d, #231b35)'}}>◈</div> :
              <OffthreadVideo muted src={staticFile('demo.mp4')} style={{width: '100%', height: '100%', objectFit: 'contain'}} />}
          </div>
          {portrait && <div dir="auto" style={{height: 162, flexShrink: 0, display: 'grid', placeItems: 'center',
            textAlign: 'center', fontSize: 45, fontWeight: 750, lineHeight: 1.15, color: '#fff',
            borderRadius: 20, padding: '10px 28px', background: '#292139', opacity: fade}}>{cue?.text}</div>}
        </div>
      </>}
    </AbsoluteFill>
  );
}

registerRoot(() => <Composition id="Campaign" component={Campaign} fps={30}
  width={1080} height={1920} durationInFrames={30}
  defaultProps={{title: 'PDFTool4U', cta: '', locale: 'en', portrait: true, cues: [], duration: 1,
    brand: 'PDFTool4U', accent: '#d9baf7', graphic: false, destination: '', recipe: 'tour'}}
  calculateMetadata={({props}) => ({
    width: props.portrait ? 1080 : 1920,
    height: props.portrait ? 1920 : 1080,
    durationInFrames: Math.ceil((props.duration + END_SECONDS) * 30),
  })} />);
