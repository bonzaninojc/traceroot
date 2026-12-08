'use strict';

{
  const story = document.querySelector('.scroll-story');
  const stage = story.querySelector('.story-stage');
  const scenes = [...story.querySelectorAll('.story-scene')].map(scene => ({
    scene,
    copy: scene.querySelector('.story-copy'),
    art: scene.querySelector('.story-art')
  }));
  const chapters = [...story.querySelectorAll('.story-rail span')];
  const halo = story.querySelector('.story-halo');
  const header = document.querySelector('.site-header');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const tall = matchMedia('(min-height: 650px)');
  const root = document.documentElement;

  let frame = 0;
  let activeChapter = -1;
  let enabled = false;
  let sectionTop = 0;
  let travel = 1;

  const clamp = value => Math.max(0, Math.min(1, value));
  const smooth = value => value * value * (3 - 2 * value);

  function paint(position) {
    const current = Math.round(position);
    scenes.forEach(({ scene, copy, art }, index) => {
      const distance = index - position;
      const opacity = smooth(clamp(1 - Math.abs(distance)));
      const copyOpacity = smooth(clamp(1 - Math.abs(distance) * 1.85));
      copy.style.opacity = copyOpacity.toFixed(3);
      art.style.opacity = opacity.toFixed(3);
      scene.style.visibility = opacity > .002 ? 'visible' : 'hidden';
      copy.style.transform = `translateY(${distance * 13}px)`;
      art.style.transform = `translateY(${distance * 24}px) scale(${.96 + opacity * .04})`;
    });

    halo.style.transform = `translate3d(${position * -7}%, ${position * 2}%, 0) scale(${1 + position * .08})`;
    if (current !== activeChapter) {
      activeChapter = current;
      chapters.forEach((chapter, index) => chapter.toggleAttribute('data-active', index === current));
    }
  }

  function update() {
    frame = 0;
    if (enabled) {
      const progress = clamp((window.scrollY - sectionTop) / travel);
      // Keep a short pause at the ends. Every other scroll movement advances the story.
      paint(clamp((progress - .06) / .88) * (scenes.length - 1));
    }
  }

  function schedule() {
    if (enabled && !frame) frame = requestAnimationFrame(update);
  }

  function measure() {
    if (!enabled) return;
    const headerHeight = header.offsetHeight;
    story.style.setProperty('--story-header', `${headerHeight}px`);
    sectionTop = story.getBoundingClientRect().top + window.scrollY - headerHeight;
    travel = Math.max(1, story.offsetHeight - stage.offsetHeight);
    schedule();
  }

  function configure() {
    enabled = !reduced.matches && tall.matches;
    root.classList.toggle('story-scroll', enabled);
    if (enabled) {
      measure();
      update();
    } else {
      scenes.forEach(({ scene, copy, art }) => {
        scene.style.removeProperty('visibility');
        for (const layer of [copy, art]) {
          layer.style.removeProperty('opacity');
          layer.style.removeProperty('transform');
        }
      });
      halo.style.removeProperty('transform');
    }
  }

  addEventListener('scroll', schedule, { passive: true });
  addEventListener('resize', measure);
  reduced.addEventListener('change', configure);
  tall.addEventListener('change', configure);
  new ResizeObserver(measure).observe(document.body);
  configure();
}
