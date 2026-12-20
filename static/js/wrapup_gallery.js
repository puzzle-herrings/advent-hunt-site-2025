const lightbox = new PhotoSwipeLightbox({
  gallery: ".wrapup-gallery",
  children: "a[data-pswp-width]",
  pswpModule: PhotoSwipe,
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
