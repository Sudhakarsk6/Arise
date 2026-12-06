"""Colour tokens for dark / light mode. Call apply(mode) BEFORE the UI is built (the mode changes on next start)."""
DARK = dict(
    BG=(0, 0, 0, 1), CARD=(.063, .075, .071, 1), LINE=(1, 1, 1, .07), ACC=(.349, .761, .596, 1), ONACC=(0, 0, 0, 1),
    TXT=(.96, .97, .97, 1), SOFT=(.78, .81, .80, 1), MUT=(.60, .65, .63, 1), GHOST=(.12, .135, .13, 1),
    DANGER=(.75, .22, .30, 1), CHIP=(.05, .15, .11, 1), CHIPTXT=(.55, .90, .75, 1), SEGOFF=(.10, .115, .11, 1),
    FIELD=(.086, .098, .094, 1), CODEBG=(.035, .04, .04, 1), CODEFG=(.80, .95, .88, 1), MONO=(.70, .78, .74, 1),
    NAVBG=(.02, .027, .024, 1), TRACK=(.12, .14, .13, 1), RED=(1, .54, .56, 1), TOGGLEOFF=(.19, .21, .20, 1),
    HINT=(.45, .47, .58, 1), SPLASH=(.259, .443, .369, 1), OKBG=(.05, .165, .125, 1),
    FIELD_IMG="assets/field_bg.png", FIELD_IMG_ACTIVE="assets/field_bg_active.png")
LIGHT = dict(
    BG=(.957, .969, .965, 1), CARD=(1, 1, 1, 1), LINE=(0, 0, 0, .09), ACC=(.118, .549, .392, 1), ONACC=(1, 1, 1, 1),
    TXT=(.055, .078, .071, 1), SOFT=(.243, .298, .275, 1), MUT=(.408, .455, .431, 1), GHOST=(.89, .92, .905, 1),
    DANGER=(.78, .24, .28, 1), CHIP=(.894, .945, .922, 1), CHIPTXT=(.118, .549, .392, 1), SEGOFF=(.90, .93, .915, 1),
    FIELD=(.92, .945, .93, 1), CODEBG=(.93, .95, .94, 1), CODEFG=(.08, .28, .18, 1), MONO=(.25, .35, .30, 1),
    NAVBG=(1, 1, 1, 1), TRACK=(.886, .918, .902, 1), RED=(.78, .24, .28, 1), TOGGLEOFF=(.74, .78, .76, 1),
    HINT=(.45, .5, .48, 1), SPLASH=(.259, .443, .369, 1), OKBG=(.86, .94, .90, 1),
    FIELD_IMG="assets/field_bg_light.png", FIELD_IMG_ACTIVE="assets/field_bg_light_active.png")
MODE = "dark"


def apply(mode):
    global MODE
    MODE = mode if mode in ("dark", "light") else "dark"
    g = globals()
    for k, v in (DARK if MODE == "dark" else LIGHT).items():
        g[k] = v
    return MODE


apply("dark")
