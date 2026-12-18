import { useId } from 'react'

/**
 * Login hero art: deep navy sky fading into a sunset horizon, a slowly sinking sun,
 * and a fence silhouette along the bottom. Pure SVG/CSS (no images).
 */
export function SunsetHorizon() {
  const sun = useId()
  const glow = useId()
  const haze = useId()
  const posts = Array.from({ length: 23 }, (_, i) => i)
  return (
    <div aria-hidden className="absolute inset-0 overflow-hidden">
      {/* sky */}
      <div
        className="animate-horizon absolute inset-0"
        style={{
          backgroundImage:
            'linear-gradient(180deg, #070914 0%, #0d1130 28%, #1d1b4a 46%, #4a2462 60%, #a43c6e 72%, #ec6a4f 82%, #fcb15a 92%, #fdd08a 100%)',
        }}
      />
      {/* stars */}
      <svg className="absolute inset-x-0 top-0 h-1/2 w-full opacity-70" preserveAspectRatio="none" viewBox="0 0 100 50">
        {[
          [8, 6],
          [18, 14],
          [27, 4],
          [39, 11],
          [52, 7],
          [61, 16],
          [72, 5],
          [83, 12],
          [91, 3],
          [14, 24],
          [47, 22],
          [77, 26],
          [33, 30],
          [95, 20],
        ].map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={i % 3 === 0 ? 0.28 : 0.18} fill="#fff" opacity={0.4 + (i % 4) * 0.15} />
        ))}
      </svg>

      <svg className="absolute inset-x-0 bottom-0 h-[46%] w-full" viewBox="0 0 1000 620" preserveAspectRatio="xMidYMax slice">
        <defs>
          <radialGradient id={sun} cx="50%" cy="40%" r="60%">
            <stop offset="0" stopColor="#FFE3A3" />
            <stop offset=".55" stopColor="#FDB45C" />
            <stop offset="1" stopColor="#F2704E" />
          </radialGradient>
          <radialGradient id={glow} cx="50%" cy="50%" r="50%">
            <stop offset="0" stopColor="#FDB45C" stopOpacity=".75" />
            <stop offset=".5" stopColor="#F2704E" stopOpacity=".25" />
            <stop offset="1" stopColor="#C2417A" stopOpacity="0" />
          </radialGradient>
          <linearGradient id={haze} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#0B0D17" stopOpacity="0" />
            <stop offset="1" stopColor="#0B0D17" stopOpacity=".9" />
          </linearGradient>
        </defs>

        <ellipse className="animate-glow" cx="560" cy="470" rx="420" ry="190" fill={`url(#${glow})`} />
        <g className="animate-sun-sink">
          <circle cx="560" cy="478" r="112" fill={`url(#${sun})`} />
        </g>

        {/* distant hills */}
        <path d="M0 470 C120 440 230 452 340 462 S560 430 690 448 S880 470 1000 452 V620 H0Z" fill="#2a1638" opacity=".75" />
        <path d="M0 500 C160 480 300 492 450 498 S720 480 860 492 S960 500 1000 496 V620 H0Z" fill="#160d26" />

        {/* fence silhouette */}
        <g fill="#07060f">
          <rect x="0" y="528" width="1000" height="9" />
          <rect x="0" y="560" width="1000" height="9" />
          {posts.map((i) => {
            const x = 12 + i * 44
            const h = 92 + ((i * 7) % 3) * 6
            return <path key={i} d={`M${x} 620 V${620 - h} l9 -12 l9 12 V620Z`} />
          })}
          <rect x="0" y="600" width="1000" height="20" />
        </g>
        <rect x="0" y="380" width="1000" height="240" fill={`url(#${haze})`} opacity=".35" />
      </svg>
    </div>
  )
}
