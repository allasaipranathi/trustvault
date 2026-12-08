import './HolographicVaultShield.css';

/**
 * Shared 3D holographic shield and volumetric rotating glowing padlock centerpiece.
 * Combines continuous Y-axis rotation, gentle X-axis tilt, breathing zoom,
 * vertical float, and synchronized cyan/electric-blue glow pulses.
 */
export function HolographicVaultShield({ className = '' }) {
  return (
    <div className={`tv-holo-stage ${className}`.trim()} aria-hidden="true">
      {/* Synchronized ambient holographic glow aura & soft light waves */}
      <div className="tv-holo-aura" />
      <div className="tv-holo-wave tv-holo-wave--outer" />
      <div className="tv-holo-wave tv-holo-wave--inner" />

      {/* Outer translucent holographic shield */}
      <div className="tv-holo-shield">
        <svg
          className="tv-holo-shield__svg"
          viewBox="0 0 240 272"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="tvShieldStroke" x1="28" y1="12" x2="212" y2="256" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#8CF0FF" />
              <stop offset="45%" stopColor="#36C5E8" />
              <stop offset="82%" stopColor="#536DFE" />
              <stop offset="100%" stopColor="#9565F5" />
            </linearGradient>

            <linearGradient id="tvShieldFill" x1="120" y1="14" x2="120" y2="258" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#36C5E8" stopOpacity="0.22" />
              <stop offset="50%" stopColor="#1D2F7A" stopOpacity="0.44" />
              <stop offset="100%" stopColor="#0C1335" stopOpacity="0.72" />
            </linearGradient>

            <linearGradient id="tvShieldSweep" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
              <stop offset="40%" stopColor="#6CE5FF" stopOpacity="0" />
              <stop offset="50%" stopColor="#C8F7FF" stopOpacity="0.34" />
              <stop offset="60%" stopColor="#6CE5FF" stopOpacity="0" />
              <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
            </linearGradient>

            <clipPath id="tvShieldClip">
              <path d="M120 14L214 48V122C214 185 174 234 120 258C66 234 26 185 26 122V48L120 14Z" />
            </clipPath>
          </defs>

          {/* Outer orbital ring behind shield */}
          <ellipse
            cx="120"
            cy="136"
            rx="108"
            ry="108"
            stroke="#36C5E8"
            strokeOpacity="0.16"
            strokeWidth="1"
            strokeDasharray="4 8"
          />

          {/* Outer shield silhouette */}
          <path
            d="M120 14L214 48V122C214 185 174 234 120 258C66 234 26 185 26 122V48L120 14Z"
            fill="url(#tvShieldFill)"
            stroke="url(#tvShieldStroke)"
            strokeWidth="2.6"
          />

          {/* Inner holographic bevel frame */}
          <path
            d="M120 28L200 57V121C200 176 165 219 120 241C75 219 40 176 40 121V57L120 28Z"
            stroke="#6CE5FF"
            strokeOpacity="0.42"
            strokeWidth="1.25"
            strokeDasharray="6 4"
          />

          {/* Futuristic HUD circuit traces */}
          <path
            d="M50 72H74L84 82M190 72H166L156 82M54 166H78L88 156M186 166H162L152 156"
            stroke="#6CE5FF"
            strokeOpacity="0.52"
            strokeWidth="1.3"
            strokeLinecap="round"
          />
          <circle cx="120" cy="28" r="3.2" fill="#8CF0FF" fillOpacity="0.9" />
          <circle cx="120" cy="241" r="2.8" fill="#9565F5" fillOpacity="0.9" />

          {/* Diagonal specular light sweep clipped inside shield */}
          <g clipPath="url(#tvShieldClip)">
            <rect
              className="tv-holo-shield__sweep"
              x="-140"
              y="-30"
              width="120"
              height="340"
              fill="url(#tvShieldSweep)"
            />
          </g>
        </svg>

        {/* Centered 3D volumetric holographic padlock (zoom + float + tilt + Y-rotation + glow) */}
        <div className="tv-holo-lock-anchor">
          <div className="tv-holo-lock-zoom">
            <div className="tv-holo-lock-float">
              <div className="tv-holo-lock-tilt">
                <div className="tv-holo-lock-3d">
                  {/* Multi-depth 3D glowing shackle slices */}
                  {[-10, -5, 0, 5, 10].map((zOffset) => (
                    <svg
                      key={zOffset}
                      className={`tv-holo-shackle ${zOffset === 0 ? 'is-core' : ''}`}
                      style={{ '--z': `${zOffset}px` }}
                      viewBox="0 0 88 64"
                      fill="none"
                    >
                      <path
                        d="M22 60V31C22 17.745 31.85 7 44 7C56.15 7 66 17.745 66 31V60"
                        stroke={zOffset === 0 ? '#B6F5FF' : '#36C5E8'}
                        strokeOpacity={zOffset === 0 ? '0.98' : '0.72'}
                        strokeWidth={zOffset === 0 ? '10' : '8.5'}
                        strokeLinecap="round"
                      />
                    </svg>
                  ))}

                  {/* True 3D Padlock Body Box */}
                  <div className="tv-holo-body">
                    <div className="tv-holo-face tv-holo-face--front">
                      <span className="tv-holo-face__rim" />
                      <svg className="tv-holo-keyhole" viewBox="0 0 36 44" fill="none">
                        <circle cx="18" cy="15" r="7" fill="#070D28" stroke="#8CF0FF" strokeWidth="2.1" />
                        <path
                          d="M14.5 20L12.5 35H23.5L21.5 20"
                          fill="#070D28"
                          stroke="#8CF0FF"
                          strokeWidth="2.1"
                          strokeLinejoin="round"
                        />
                        <circle cx="18" cy="15" r="3" fill="#8CF0FF" />
                      </svg>
                    </div>

                    <div className="tv-holo-face tv-holo-face--back">
                      <span className="tv-holo-face__rim" />
                      <svg className="tv-holo-keyhole" viewBox="0 0 36 44" fill="none">
                        <circle cx="18" cy="15" r="7" fill="#070D28" stroke="#8CF0FF" strokeWidth="2.1" />
                        <path
                          d="M14.5 20L12.5 35H23.5L21.5 20"
                          fill="#070D28"
                          stroke="#8CF0FF"
                          strokeWidth="2.1"
                          strokeLinejoin="round"
                        />
                        <circle cx="18" cy="15" r="3" fill="#8CF0FF" />
                      </svg>
                    </div>

                    <div className="tv-holo-face tv-holo-face--left" />
                    <div className="tv-holo-face tv-holo-face--right" />
                    <div className="tv-holo-face tv-holo-face--top" />
                    <div className="tv-holo-face tv-holo-face--bottom" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Subtle glowing pedestal beneath the holographic shield */}
      <div className="tv-holo-pedestal" />
    </div>
  );
}
