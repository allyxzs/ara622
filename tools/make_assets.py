#!/usr/bin/env python3
"""Gera assets/print.png e assets/demo.gif (820x460) — esteira de fábrica
com os pacotes reais da demo do ARA 622. Requer Pillow (só p/ gerar assets)."""
import os

from PIL import Image, ImageDraw, ImageFont

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
W, H = 820, 460
PACOTES = [
    ("relatorio", "SOMA 42 ✓", (30, 107, 60)),
    ("hash-backup", "SHA-256 ✓", (30, 107, 60)),
    ("sincronizar", "3ª TENT. ✓", (30, 107, 60)),
    ("importacao", "MORTA ✗", (160, 38, 26)),
    ("lembrete", "t=30s ✓", (30, 107, 60)),
    ("urgente", "1º DA FILA ✓", (30, 107, 60)),
]


def fonte(tamanho, negrito=False):
    nome = "DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf"
    for pasta in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/"):
        caminho = os.path.join(pasta, nome)
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def cena(deslocamento):
    img = Image.new("RGB", (W, H), (43, 47, 51))
    d = ImageDraw.Draw(img)
    d.text((36, 26), "ARA 622 — Fila de Tarefas", font=fonte(34, True), fill=(245, 197, 66))
    d.text((36, 70), "esteira local · retry com backoff · dead-letter · 5 concluídas, 1 morta, 9 tentativas",
           font=fonte(17), fill=(185, 192, 199))
    # faixa de segurança
    for x in range(0, W, 36):
        d.polygon([(x, 108), (x + 18, 108), (x + 8, 126), (x - 10, 126)], fill=(245, 197, 66))
    # cinta
    d.rounded_rectangle([30, 150, 790, 356], 12, fill=(34, 38, 42), outline=(25, 28, 31), width=5)
    for x in range(30 - (deslocamento % 92), 790, 92):
        d.line([(x, 156), (x, 350)], fill=(58, 63, 69), width=8)
    # pacotes
    for i, (nome, carimbo, cor) in enumerate(PACOTES):
        x = 52 + i * 122 + deslocamento // 3
        if x > 700:
            x -= 732
        y = 196
        d.rounded_rectangle([x, y, x + 108, y + 104], 6, fill=(217, 169, 96), outline=(122, 85, 32), width=3)
        d.rectangle([x + 46, y, x + 62, y + 104], fill=(255, 244, 214))
        d.text((x + 8, y + 10), nome, font=fonte(14, True), fill=(58, 42, 16))
        d.text((x + 8, y + 34), f"t00{i + 1}", font=fonte(13), fill=(58, 42, 16))
        d.rounded_rectangle([x + 6, y + 66, x + 102, y + 92], 4, outline=cor, width=3)
        d.text((x + 10, y + 71), carimbo, font=fonte(12, True), fill=cor)
    # roletes
    for i in range(11):
        cx = 70 + i * 68
        d.ellipse([cx - 17, 368, cx + 17, 402], fill=(207, 214, 221), outline=(25, 28, 31), width=4)
        ang = deslocamento * 4 + i * 30
        import math
        d.line([(cx, 385), (cx + 14 * math.cos(math.radians(ang)), 385 + 14 * math.sin(math.radians(ang)))],
               fill=(25, 28, 31), width=4)
    d.text((36, 420), "127.0.0.1:6220 · simulação local rotulada · segredos mascarados",
           font=fonte(16), fill=(185, 192, 199))
    return img


def main():
    os.makedirs(os.path.join(RAIZ, "assets"), exist_ok=True)
    cena(0).save(os.path.join(RAIZ, "assets", "print.png"))
    quadros = [cena(i * 18) for i in range(12)]
    quadros[0].save(os.path.join(RAIZ, "assets", "demo.gif"), save_all=True,
                    append_images=quadros[1:], duration=220, loop=0)
    print("assets/print.png e assets/demo.gif gerados (820x460, 12 quadros)")


if __name__ == "__main__":
    main()
