const lightbox = new PhotoSwipeLightbox({
  gallery: ".wrapup-gallery",
  children: "a[data-pswp-width]",
  pswpModule: PhotoSwipe,
  showHideAnimationType: "fade",
});

// Each group shows one stack; open it at the group's first image so its sketches play forward.
lightbox.addFilter("clickedIndex", (clickedIndex, e) => {
  const group = e.target.closest(".gallery-group");
  if (!group) return clickedIndex;
  const links = [...document.querySelectorAll(".wrapup-gallery a[data-pswp-width]")];
  return links.indexOf(group.querySelector("a[data-pswp-width]"));
});

lightbox.on("uiRegister", () => {
  lightbox.pswp.ui.registerElement({
    name: "wrapup-caption",
    appendTo: "root",
    onInit: (el, pswp) => {
      pswp.on("change", () => {
        el.textContent = pswp.currSlide.data.element?.dataset.caption ?? "";
      });
    },
  });
});

lightbox.init();
