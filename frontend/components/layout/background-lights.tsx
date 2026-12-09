/**
 * Three soft red lights behind every page, one for each Mac Studio. The frosted glass of the cards
 * and the side bar blurs them. They come on one after another when the portal opens, then drift slowly.
 */
const LIGHTS = [
  { position: "-left-[8%] -top-[18%] size-[52vw]", color: "var(--light-strong)", delay: "0s, 1.4s" },
  { position: "-right-[10%] top-[6%] size-[46vw]", color: "var(--light-soft)", delay: "0.25s, 1.65s" },
  { position: "left-[30%] -bottom-[30%] size-[50vw]", color: "var(--light-strong)", delay: "0.5s, 1.9s" },
]

export function BackgroundLights() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      {LIGHTS.map((light) => (
        <div
          key={light.position}
          className={`absolute ${light.position} animate-light-on rounded-full`}
          style={{
            background: `radial-gradient(circle, ${light.color}, transparent 65%)`,
            animationDelay: light.delay,
          }}
        />
      ))}
    </div>
  )
}
