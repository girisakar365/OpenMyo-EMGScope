Place Hanken Grotesk and JetBrains Mono .ttf files here (both are free/open-license
fonts) to have the app bundle them at startup instead of relying on them being
pre-installed on the target machine:

  HankenGrotesk-Regular.ttf
  HankenGrotesk-Bold.ttf
  JetBrainsMono-Regular.ttf

Get them from Google Fonts / fonts.google.com. If this folder is left empty,
main.py's addApplicationFont calls simply no-op and Qt falls back to the
nearest installed system font — the app still runs fine either way.
