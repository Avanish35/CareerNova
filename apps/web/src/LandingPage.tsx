import { Link } from 'react-router-dom'
import hero from './career-hero.webp'

const steps = [
  ['Reflect on your interests', 'Take short assessments and see the patterns in what you enjoy and how you approach decisions.'],
  ['Compare career matches', 'See how each career aligns with your profile, including where you have strengths and where you can grow.'],
  ['Plan your next move', 'Explore school streams, degrees and entrance exams, and get practical steps for building relevant skills.'],
]

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#faf8f0] text-[#19362c]">
      <header className="border-b border-[#dcded0]">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-9">
          <Link to="/" className="flex items-center gap-2.5 text-xl font-bold tracking-tight">
            <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-[#19362c] text-xl text-[#e3ecb2]">✦</span>
            CareerNova
          </Link>
          <div className="flex items-center gap-5 text-sm font-semibold">
            <a href="#how-it-works" className="hidden hover:underline sm:inline">How it works</a>
            <Link to="/account" className="rounded-full border border-[#19362c] px-4 py-2.5 hover:bg-[#e9ecdc]">Sign in</Link>
          </div>
        </nav>
      </header>
      <main>
        <section aria-labelledby="landing-title" className="mx-auto grid max-w-7xl items-center gap-9 px-5 py-10 sm:px-9 sm:py-16 lg:grid-cols-[0.95fr_1.05fr] lg:gap-14 lg:py-20">
          <div>
            <p className="mb-5 text-xs font-bold tracking-[0.15em] uppercase">Career guidance for Classes 9–12</p>
            <h1 id="landing-title" className="max-w-[10ch] font-serif text-[clamp(3.25rem,8vw,6.5rem)] leading-[0.93] tracking-[-0.055em]">
              Find a direction <em className="text-[#476344]">that fits you.</em>
            </h1>
            <p className="mt-6 max-w-md text-base leading-relaxed text-[#44564a] sm:text-lg">
              Explore what interests you, understand why careers match your profile, and see which subjects and skills can help you get there.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-4">
              <Link to="/account?mode=register" className="inline-flex items-center gap-3 rounded-full bg-[#19362c] px-6 py-3.5 font-semibold text-white hover:bg-[#315643]">
                Get started <span aria-hidden="true">↗</span>
              </Link>
              <a href="#how-it-works" className="font-semibold underline decoration-[#879582] underline-offset-4 hover:decoration-current">How it works</a>
            </div>
          </div>
          <img src={hero} alt="Three students comparing notes in a school library" width="1536" height="1024"
            className="aspect-[4/3] w-full rounded-[1.75rem] object-cover sm:aspect-[3/2] lg:aspect-[4/3]" />
        </section>
        <section id="how-it-works" className="scroll-mt-5 bg-[#e9ecdc]">
          <div className="mx-auto max-w-7xl px-5 py-11 sm:px-9 sm:py-14">
            <h2 className="font-serif text-4xl tracking-tight sm:text-5xl">How CareerNova works</h2>
            <ol className="mt-8 grid gap-7 md:grid-cols-3">
              {steps.map(([title, description]) => (
                <li key={title} className="border-t border-[#aebba1] pt-4">
                  <h3 className="text-lg font-bold">{title}</h3>
                  <p className="mt-2 max-w-sm leading-relaxed text-[#44564a]">{description}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>
      <footer className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-sm sm:px-9">
        <span className="font-bold">CareerNova</span>
        <Link to="/status" className="underline underline-offset-4">System status</Link>
      </footer>
    </div>
  )
}
