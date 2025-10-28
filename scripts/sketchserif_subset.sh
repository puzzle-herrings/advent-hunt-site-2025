pyftsubset static/fonts/sketchserif/SketchSerif.woff2 --output-file=static/fonts/sketchserif/SketchSerif-latin.woff2 \
  --unicodes=U+0020-007F,U+2019 --layout-features='*' --flavor=woff2

pyftsubset static/fonts/sketchserif/SketchSerif.woff --output-file=static/fonts/sketchserif/SketchSerif-latin.woff \
  --unicodes=U+0020-007F,U+2019 --layout-features='*' --flavor=woff --with-zopfli
