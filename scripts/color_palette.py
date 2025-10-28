import colorsys

import webcolors

COLORS = {
    # "persian-orange": "#e98d47",
    "persian-orange": "#d5915d",
    "air-superiority-blue": "#6799bb",
    "anti-flash-white": "#eff1f3",
    "sky-blue": "#9DD0E6",
    "night": "#151516",
    "gunmetal": "#253237",
    "dark-cerulean": "#005A8C",
    "gold": "#FFD700",
    "engineering-orange": "#BB2D1D",
    "midnight-green": "#0A5D6F",
}


## OUTPUT EXAMPLE:
# --red-h: 359deg;
# --red-s: 47%;
# --red-l: 51%;
# --red-l-invert: 93%;
# --red: hsl(var(--red-h), var(--red-s), var(--red-l));


def main():
    for name, hex_code in COLORS.items():
        rgb = webcolors.hex_to_rgb(hex_code)
        hls = colorsys.rgb_to_hls(rgb.red / 255, rgb.green / 255, rgb.blue / 255)
        h = round(hls[0] * 360)
        l = round(hls[1] * 100)  # noqa: E741
        s = round(hls[2] * 100)
        l_invert = 93 if l < 50 else 7
        print(f"/* {name}: {hex_code} */")
        print(f"--{name}-h: {h}deg;")
        print(f"--{name}-s: {s}%;")
        print(f"--{name}-l: {l}%;")
        print(f"--{name}-l-invert: {l_invert}%;")
        print(f"--{name}: hsl(var(--{name}-h), var(--{name}-s), var(--{name}-l));")
        print()


if __name__ == "__main__":
    main()
