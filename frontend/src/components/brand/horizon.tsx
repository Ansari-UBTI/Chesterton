import { useId } from 'react'

const STARS: [number, number, number][] = [
  [6, 8, 0.9],
  [14, 22, 0.5],
  [23, 5, 0.7],
  [31, 34, 0.4],
  [38, 14, 0.8],
  [47, 27, 0.5],
  [54, 6, 0.6],
  [62, 19, 0.9],
  [71, 10, 0.5],
  [79, 30, 0.7],
  [86, 6, 0.6],
  [93, 23, 0.8],
  [11, 44, 0.35],
  [68, 41, 0.35],
  [97, 40, 0.3],
]

const SKY =
  'linear-gradient(180deg, #060814 0%, #0b0f2a 34%, #1d1847 52%, #4a2262 63%, #9a3768 72%, #df5f52 80%, #f9974f 87%, #fdc173 94%, #ffd99a 100%)'

/**
 * Login hero art: night sky fading into a sunset, a large sun setting behind a picket fence.
 * The fence is silhouetted against the brightest band of the sky, with a warm rim light on every picket.
 * The scene is width-driven and anchored to the bottom so it never sits behind the headline.
 * Pure SVG/CSS, no images. Motion is subtle and disabled for reduced-motion users.
 */
export function SunsetHorizon() {
  const sun = useId()
  const glow = useId()
  const rim = useId()
  const ground = useId()

  const POSTS = 16
  const spacing = 1000 / POSTS
  const postW = 26
  const posts = Array.from({ length: POSTS + 1 }, (_, i) => i * spacing - postW / 2)

  return (
    <div aria-hidden className="absolute inset-0 overflow-hidden" style={{ backgroundImage: SKY }}>
      {/* stars, upper sky only */}
      <svg className="absolute inset-x-0 top-0 h-1/2 w-full" viewBox="0 0 100 50" preserveAspectRatio="none">
        {STARS.map(([x, y, o], i) => (
          <circle key={i} cx={x} cy={y} r={o > 0.6 ? 0.22 : 0.15} fill="#fff" opacity={o} />
        ))}
      </svg>

      {/* sun + hills + fence, anchored to the bottom edge */}
      <svg
        className="absolute bottom-0 left-1/2 w-[max(100%,680px)] -translate-x-1/2 lg:w-[max(100%,900px)]"
        viewBox="0 0 1000 400"
      >
        <defs>
          <radialGradient id={sun} cx="50%" cy="36%" r="64%">
            <stop offset="0" stopColor="#FFF6DC" />
            <stop offset=".35" stopColor="#FFDA92" />
            <stop offset=".75" stopColor="#FDB45C" />
            <stop offset="1" stopColor="#F2704E" />
          </radialGradient>
          <radialGradient id={glow} cx="50%" cy="50%" r="50%">
            <stop offset="0" stopColor="#FFD58A" stopOpacity=".85" />
            <stop offset=".4" stopColor="#F2704E" stopOpacity=".35" />
            <stop offset="1" stopColor="#C2417A" stopOpacity="0" />
          </radialGradient>
          <linearGradient id={rim} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#F2704E" stopOpacity=".35" />
            <stop offset=".55" stopColor="#FFE0A0" stopOpacity="1" />
            <stop offset="1" stopColor="#F2704E" stopOpacity=".35" />
          </linearGradient>
          <linearGradient id={ground} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#120a1c" />
            <stop offset="1" stopColor="#040309" />
          </linearGradient>
        </defs>

        {/* glow and sun sit on the horizon, behind everything */}
        <ellipse className="animate-glow" cx="560" cy="300" rx="560" ry="190" fill={`url(#${glow})`} />
        <g className="animate-sun-sink">
          <circle cx="560" cy="300" r="118" fill={`url(#${sun})`} />
        </g>

        {/* low hills: stay below the picket tops so the fence stands against the bright sky */}
        <path d="M0 318 C140 300 260 308 380 314 S620 296 760 308 S920 320 1000 312 V400 H0Z" fill="#3a1840" opacity=".8" />
        <path d="M0 338 C180 328 340 334 500 338 S800 328 1000 334 V400 H0Z" fill="#1b0e27" />

        {/* fence */}
        <rect x="0" y="252" width="1000" height="11" fill="#07050d" />
        <rect x="0" y="318" width="1000" height="11" fill="#07050d" />
        <rect x="0" y="252" width="1000" height="1.6" fill={`url(#${rim})`} />
        <rect x="0" y="318" width="1000" height="1.6" fill={`url(#${rim})`} />
        {posts.map((x, i) => {
          const top = 200 + ((i * 37) % 3) * 5
          return (
            <g key={i}>
              <path
                d={`M${x} 400 V${top + 18} L${x + postW / 2} ${top} L${x + postW} ${top + 18} V400 Z`}
                fill="#07050d"
              />
              <path
                d={`M${x + 0.8} ${top + 18} L${x + postW / 2} ${top + 0.8} L${x + postW - 0.8} ${top + 18}`}
                fill="none"
                stroke={`url(#${rim})`}
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </g>
          )
        })}

        {/* ground */}
        <rect x="0" y="362" width="1000" height="38" fill={`url(#${ground})`} />
      </svg>
    </div>
  )
}
