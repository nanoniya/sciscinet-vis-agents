// Line engraving for the empty workspace. The paths are independent of research data.
export function Whale() {
  return (
    <svg className="whale" aria-hidden="true" viewBox="0 0 490 184" fill="none">
      <defs>
        <path id="back" d="M24 74Q38 61 54 59Q86 47 114 46Q168 31 220 38C247 41 258 51 279 45Q296 38 305 43Q293 46 296 52C337 65 389 80 419 39C411 21 377 27 365 4Q390 11 402 9Q419 9 427 26Q445 6 478 17C458 19 445 43 431 42C407 97 336 105 273 111C201 120 173 101 144 93C101 80 65 96 25 80Q20 77 24 74Z"/>
        <path id="fin" d="M155 95C183 87 207 119 226 128Q248 143 283 151Q302 156 303 165Q299 171 283 170L277 172L265 170L259 171L241 166L234 166L212 157L207 157Q173 141 153 113"/>
        <clipPath id="back-clip"><use href="#back" /></clipPath>
        <clipPath id="fin-clip"><use href="#fin" /></clipPath>
        <pattern id="hatch" width="3" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(26)">
          <path stroke="currentColor" opacity=".65" strokeWidth=".9" d="M1 0V4" />
        </pattern>
      </defs>
      <g stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
        <path fill="var(--paper)" d="M24 78C43 128 137 152 225 129C290 108 395 121 427 45L337 84L144 67Z"/>
        {Array.from({ length: 11 }, (_, i) => (
          <path key={i} strokeWidth="1.35"
            d={`M${28+i*9} ${82+i*.58}Q${53+i*10} ${130-i*2.8} ${136+i*9} ${137-i*2.6}`}/>
        ))}
        <path fill="url(#hatch)" stroke="none" d="M132 85Q154 131 187 136C285 106 375 127 422 53Z"/>
        <use href="#back" fill="currentColor" />
        <g clipPath="url(#back-clip)" stroke="var(--paper)" strokeWidth="1.15">
          {Array.from({ length: 22 }, (_, i) => (
            <path key={i} opacity={i < 9 ? .67 : .34}
              d={`M15 ${82+i*1.3}C140 ${8+i*3.5} 220 ${33+2.5*i} 290 ${56+2.5*i}Q396 ${98+i*1.65} 427 ${30+i*1.7}`}/>
          ))}
          {Array.from({length: 7}, (_, i) => (
            <path key={i} d={`M368 ${6+i} Q385 ${16+i*3} 403 ${14+i*2} Q418 ${14+i*2} 426 35Q450 ${11+i*2} 475 ${17+i}`} />
          ))}
          <path strokeWidth="2.4" d="M23 78C46 91 107 72 127 90" />
          <path d="M123 89Q132 80 147 89Q132 95 123 89Z" fill="currentColor"/>
          <circle cx="134" cy="88" r="2.6" fill="var(--paper)"/>
        </g>
        <use href="#fin" fill="currentColor"/>
        <g clipPath="url(#fin-clip)" stroke="var(--paper)" strokeWidth="1.2">
          {Array.from({length: 10}, (_, i) => (
            <path key={i} d={`M151 ${97+i*2}Q181 ${88+i*6} 214 ${125+i*3}T310 ${162+i*1.5}`} />
          ))}
        </g>
        <path d="M38 65l5-3m12-3l5-2m14-3 3-1m10-2 3-1m6 38 5 1m-60-3 3 2m17-1 5 2" strokeWidth="4" />
      </g>
    </svg>
  )
}
