export function Artwork() {
  return (
    <svg aria-hidden="true" className="art" viewBox="0 0 700 490" fill="none">
      <defs>
        <linearGradient id="slab" x2=".8" y2="1">
          <stop stopColor="#0e727a" />
          <stop offset="1" stopColor="#07253e" />
        </linearGradient>
        <linearGradient id="rim">
          <stop stopColor="#1fc0c3" />
          <stop offset=".4" stopColor="#126886" />
          <stop offset=".5" stopColor="#57fff2" />
          <stop offset=".67" stopColor="#1686a1" />
          <stop offset="1" stopColor="#30edda" />
        </linearGradient>
        <linearGradient id="shield" x2=".9" y2=".8">
          <stop stopColor="#28d7c7" />
          <stop offset=".52" stopColor="#087a84" />
          <stop offset="1" stopColor="#0a354e" />
        </linearGradient>
        <pattern id="dots" width="12" height="8" patternUnits="userSpaceOnUse">
          <circle cx="3" cy="2" r="1" fill="#71fff0" opacity=".45" />
        </pattern>
        <filter id="glow" x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="5" />
        </filter>
        <path
          id="plate"
          d="M175 250Q162 243 176 235L333 157Q350 149 367 157L524 235Q538 243 525 250L367 330Q350 338 333 330Z"
        />
        <g id="layer">
          <path
            d="M169 242V257Q169 262 177 266L333 346Q350 354 367 346L523 266Q531 262 531 257V242"
            fill="#072038"
            stroke="url(#rim)"
            strokeWidth="2"
          />
          <use
            href="#plate"
            fill="url(#slab)"
            stroke="#55eee2"
            strokeWidth="2"
          />
          <use href="#plate" fill="url(#dots)" />
          {[0, 1, 2].map((n) => (
            <circle
              key={n}
              cx={472 + n * 10}
              cy={283 - n * 5}
              r="2.3"
              fill="#62fff3"
            />
          ))}
        </g>
        <g id="pin">
          <circle r="12" fill="#15f5d6" filter="url(#glow)" opacity=".65" />
          <circle r="6" stroke="#37ddce" fill="#0a3044" />
          <circle r="3" fill="#c5fff8" />
        </g>
        <g id="wires" stroke="#28cabc" strokeWidth="1.3">
          <path
            d="M240 300 146 253 90 253 24 220M243 328 161 287H73L4 322M261 367 185 405H94L33 436M285 381 285 423 230 451H150M222 182 163 152H97L44 126M260 140 202 111 202 78 144 49M192 203 132 174H65"
            opacity=".62"
          />
          {[
            [90, 253],
            [73, 287],
            [185, 405],
            [230, 451],
            [97, 152],
            [202, 78],
            [65, 174],
          ].map(([x, y]) => (
            <use key={x} href="#pin" x={x} y={y} />
          ))}
        </g>
      </defs>
      <use href="#wires" />
      <use href="#wires" transform="translate(700) scale(-1 1)" />
      <g stroke="#199fa7" opacity=".55" strokeDasharray="4 7">
        <path d="M350 98 635 242 350 392 65 242Z" />
        <path d="M350 194 620 330 350 469 80 330Z" />
      </g>
      {[94, 47, 0].map((y) => (
        <g key={y} transform={"translate(0 " + y + ")"}>
          <use
            href="#plate"
            stroke="#03e7e3"
            strokeWidth="10"
            filter="url(#glow)"
            opacity=".42"
          />
          <use href="#layer" />
        </g>
      ))}
      <ellipse
        cx="350"
        cy="247"
        rx="83"
        ry="21"
        fill="#08daca"
        opacity=".4"
        filter="url(#glow)"
      />
      <g stroke="#51ebdc" strokeWidth="1.5">
        <ellipse cx="350" cy="247" rx="103" ry="32" strokeDasharray="5 6" />
        <ellipse cx="350" cy="247" rx="79" ry="24" />
        <path d="M350 278V319M248 247H196M452 247H504" />
        <use href="#pin" x="350" y="304" />
        <use href="#pin" x="226" y="247" />
        <use href="#pin" x="474" y="247" />
      </g>
      <path
        id="crest"
        d="M350 34Q399 66 453 75V137Q453 210 350 262Q247 210 247 137V75Q301 66 350 34Z"
        fill="url(#shield)"
        stroke="#9ffff4"
        strokeWidth="3"
      />
      <use href="#crest" stroke="#37ffed" filter="url(#glow)" opacity=".35" />
      <path
        d="M350 50Q390 76 439 86V137Q439 201 350 246Q261 201 261 137V86Q310 76 350 50Z"
        stroke="#77fff0"
        strokeWidth="1.6"
        fill="#032e43"
        fillOpacity=".28"
      />
      <path
        d="M350 51V245Q439 201 439 137V86Q390 76 350 51"
        fill="#00223b"
        opacity=".26"
      />
      <g stroke="#aefff3" strokeWidth="6" strokeLinejoin="round">
        <path d="M306 111V127L350 157 394 127V111M350 100V200" />
      </g>
      {[
        [306, 111],
        [394, 111],
        [350, 100],
        [350, 157],
        [350, 200],
      ].map(([x, y]) => (
        <g key={x + "-" + y}>
          <circle cx={x} cy={y} r="15" fill="#32ffed" filter="url(#glow)" />
          <circle
            cx={x}
            cy={y}
            r={y === 157 ? 13 : 10}
            stroke="#c3fff7"
            strokeWidth="4"
            fill="#129d99"
          />
        </g>
      ))}
    </svg>
  );
}
