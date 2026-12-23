import './style.css'

// Reveal sections as they scroll in.
const io = new IntersectionObserver(entries => {
  for (const e of entries) if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target) }
}, {rootMargin: '0px 0px -8% 0px'})
document.querySelectorAll('.reveal').forEach(el => io.observe(el))

// Nav background once the page scrolls.
const nav = document.querySelector('.nav')!
const onScroll = (): void => { nav.classList.toggle('scrolled', scrollY > 40) }
addEventListener('scroll', onScroll, {passive: true}); onScroll()

// Cursor-following glow on product cards.
document.querySelectorAll<HTMLElement>('.product').forEach(card => {
  card.addEventListener('pointermove', e => {
    const r = card.getBoundingClientRect()
    card.style.setProperty('--mx', `${e.clientX - r.left}px`)
    card.style.setProperty('--my', `${e.clientY - r.top}px`)
  })
})

// Hero 3D: the poster (a Cycles render of the same board) stays until WebGL draws.
const hero = document.querySelector<HTMLElement>('.hero')!
const canvas = hero.querySelector<HTMLCanvasElement>('.hero-canvas')!
const gl = document.createElement('canvas').getContext('webgl2')
if (gl) {
  import('./scene').then(m => m.startHero(canvas, () => hero.classList.add('live'))).catch(err => {
    console.warn('hero scene unavailable, keeping the poster', err)
  })
}
