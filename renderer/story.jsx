import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

const LABELS = {
  en: ['The problem', 'The solution', 'The result'],
  es: ['El problema', 'La solución', 'El resultado'],
  hi: ['समस्या', 'समाधान', 'नतीजा'],
  ja: ['課題', '解決方法', '結果'],
};

export function StoryAnimation({phase, accent, elapsed, locale, pdf}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const stepTime = Math.max(0, elapsed);
  const entrance = interpolate(stepTime, [0, 0.4], [0, 1], {extrapolateRight: 'clamp'});
  const bob = Math.sin(frame / fps * Math.PI * 1.2) * 7;
  const label = (LABELS[locale.split('-')[0]] || LABELS.en)[phase];
  const arm = phase === 0 ? 'M162 246 Q130 251 114 223 M164 245 Q194 235 204 207'
    : phase === 1 ? 'M164 245 Q198 270 236 250 M164 247 Q128 277 107 268'
      : 'M163 245 Q136 223 119 178 M162 245 Q196 220 222 176';
  return <AbsoluteFill style={{position: 'relative', flex: 1, minHeight: 0, background: '#201832',
    borderRadius: 30, overflow: 'hidden', border: '2px solid #574577'}}>
    <svg viewBox="55 78 455 316" width="100%" height="100%" role="img" aria-label={label}>
      <defs><radialGradient id="story-glow"><stop stopColor="#493373"/><stop offset="1" stopColor="#201832"/></radialGradient></defs>
      <rect width="560" height="460" fill="url(#story-glow)"/>
      <circle cx="150" cy="150" r="98" fill="none" stroke="#9e84d3" opacity=".24"/>
      <circle cx="150" cy="150" r="124" fill="none" stroke="#9e84d3" opacity=".15"/>
      <path d="M65 372H494" stroke="#776198" strokeWidth="2"/>
      <g transform={`translate(0 ${bob})`} stroke="#fbf6ff" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <circle cx="164" cy="181" r="35"/>
        <path d="M162 217L162 299L126 368 M162 299L199 368"/>
        <path d={arm}/>
        <path d={phase === 0 ? 'M151 196Q165 185 178 196' : 'M151 190Q165 204 178 190'} strokeWidth="4"/>
        <path d="M151 175h1 M178 175h1" strokeWidth="5"/>
      </g>
      <g opacity={entrance} transform={`translate(${(1 - entrance) * 48} 0)`}>
        <rect x="275" y="101" width="183" height="250" rx="22" fill={phase === 2 ? accent : '#33254a'} stroke={accent} strokeWidth="3"/>
        {phase === 0 ? <>
          <circle cx="367" cy="195" r="39" fill="#f5cf7c"/>
          <path d="M367 174v24m0 15h.1" fill="none" stroke="#302239" strokeWidth="8" strokeLinecap="round"/>
          <path d="M319 275h94m-94 22h65" stroke={accent} strokeWidth="8" strokeLinecap="round" opacity=".6"/>
        </> : phase === 1 ? <>
          <rect x="307" y="148" width="118" height="105" rx="13" fill={accent}/>
          <circle cx="393" cy="177" r="11" fill="#fff"/>
          <path d="M319 238l27-40 25 28 17-14 25 26z" fill="#603ea3"/>
          <path d="M366 270v43m-17-19 17 19 17-19" fill="none" stroke={accent} strokeWidth="7" strokeLinecap="round" strokeLinejoin="round"/>
        </> : <>
          <path d="M324 189h84m-84 23h64m-64 23h76" stroke="#35224e" strokeWidth="7" strokeLinecap="round"/>
          {pdf && <text x="365" y="166" textAnchor="middle" fill="#35224e" fontWeight="900" fontSize="25">PDF</text>}
          <circle cx="368" cy="283" r="29" fill="#34224e"/>
          <path d="M353 284l11 11 19-23" fill="none" stroke="#fff" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round"/>
        </>}
      </g>
    </svg>
    <div style={{position: 'absolute', top: 22, left: 24, color: accent, fontSize: 25, fontWeight: 800}}>{label}</div>
  </AbsoluteFill>;
}
