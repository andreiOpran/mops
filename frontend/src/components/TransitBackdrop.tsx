import city1920 from '@/assets/home-city-1920.webp'
import city2880 from '@/assets/home-city-2880.webp'
import city3840 from '@/assets/home-city-3840.webp'

// Decorative background for the home page: a pale city illustration with transit
// lines and vehicles, anchored to the bottom and fading into the page at the top.
// Three sizes, so every screen (including scaled / high-density ones) gets one at
// least as wide as it draws it and the picture is never stretched. In the dark
// theme the same picture is inverted into a dark version (index.css).
function TransitBackdrop() {
  return (
    <img
      src={city1920}
      srcSet={`${city1920} 1920w, ${city2880} 2880w, ${city3840} 3840w`}
      // drawn width: the screen width, or more on tall screens where the sides are cropped
      sizes="(orientation: portrait) 120vh, 100vw"
      alt=""
      aria-hidden
      draggable={false}
      decoding="async"
      className="home-city pointer-events-none absolute inset-x-0 bottom-0 h-[80%] w-full object-cover object-bottom select-none [mask-image:linear-gradient(to_bottom,transparent,black_35%)]"
    />
  )
}

export default TransitBackdrop
