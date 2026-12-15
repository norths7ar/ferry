export default function Sea() {
  return (
    <div className="sea" aria-hidden="true">
      <svg viewBox="0 0 1600 400" preserveAspectRatio="none">
        <defs>
          <linearGradient id="water" x2="0" y2="1">
            <stop stopColor="light-dark(#81c6ee,#214577)" />
            <stop offset=".38" stopColor="light-dark(#b8dff9,#172e50)" />
            <stop offset="1" stopColor="var(--f-bg)" />
          </linearGradient>
          <linearGradient id="mist">
            <stop stopColor="var(--f-bg)" />
            <stop offset=".26" stopColor="var(--f-bg)" stopOpacity=".94" />
            <stop offset=".67" stopColor="var(--f-bg)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          fill="light-dark(#c3d9f3,#354e79)"
          d="M0 197 630 171 743 157 808 167 878 156 910 159 960 145 994 149 1038 164 1120 175 1200 171 1274 147 1300 149 1373 126 1425 133 1530 100 1600 110V230H0Z"
        />
        <path
          fill="light-dark(#93bbe6,#263c61)"
          d="M0 209 510 170 667 184 750 171 854 188 920 182 1012 201 1240 200 1320 175 1370 173 1410 153 1445 154 1515 132 1600 148V220H0Z"
        />
        <path
          fill="light-dark(#588fc8,#122748)"
          d="M1260 207 1380 182 1420 185 1490 163 1530 166 1600 141V211Z"
        />
        <path fill="url(#water)" d="M0 205H1600V400H0Z" />
        {Array.from({ length: 128 }, (_, i) => (
          <rect
            key={i}
            x={(i * 391) % 1600}
            y={207 + ((i * i) % 113)}
            width={12 + (i % 9) * 7}
            height={i % 3 === 0 ? 2 : 1}
            fill="light-dark(white,#5c86b6)"
            opacity={0.16 + (i % 5) * 0.087}
          />
        ))}
        <path fill="url(#mist)" d="M0 0H1600V400H0Z" />
      </svg>
      <svg className="vessel" viewBox="0 0 330 230">
        <g stroke="light-dark(#456690,#98b2dd)" strokeWidth="1.6" fill="none" strokeLinecap="round">
          <path d="M14 81q6-2 10 3 2-6 9-7M57 60q5-1 8 3 3-5 8-5M85 94q4-1 6 2 2-4 6-4" />
        </g>
        <path fill="#fff" d="M174 33Q149 114 104 156L174 150Z" />
        <path fill="#f7fbff" d="M179 63Q210 114 223 156L179 150Z" />
        <path
          fill="#396ae2"
          d="M174 33Q149 114 104 156L125 154Q161 97 174 33M179 63Q210 114 223 156L207 154Z"
        />
        <path stroke="#31518a" strokeWidth="2" d="M176 27V164" />
        <path fill="#ff7355" d="M177 27l25 5-25 6Z" />
        <path fill="#1f427a" d="M95 161Q156 166 235 158L219 171H112Z" />
        <path fill="#fff" d="M42 172h234l-79 3H99Z" />
        <path
          opacity=".35"
          fill="#4885c9"
          d="M111 176h109l-13 4h-73zm17 8h84l-12 3h-57zm23 9h46l-16 3Z"
        />
      </svg>
    </div>
  );
}
