import os
from PIL import Image, ImageDraw, ImageFont

# --- Configuration ---
TEXT = "FOCUS-READER"
# We highlight the 'R' (Index 6) to balance the visual weight
# FOCUS- (6 chars) | R | EADER (5 chars)
HIGHLIGHT_INDEX = 6

COLORS = {
    "bg": "#2E3440",  # Nord Dark
    "bar": "#4C566A",  # Nord Gray
    "text": "#D8DEE9",  # Nord White
    "accent": "#BF616A",  # Nord Red
}

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))


def generate_svg():
    """Generates the clean SVG vector file based on your design."""
    # Split text for SVG tspan
    pre_text = TEXT[:HIGHLIGHT_INDEX]
    highlight_char = TEXT[HIGHLIGHT_INDEX]
    post_text = TEXT[HIGHLIGHT_INDEX + 1 :]

    svg_content = f"""<svg width="512" height="512" viewBox="0 0 512 512" xmlns="http://www.w3.org/2000/svg">
  <rect width="512" height="512" rx="100" fill="#2E3440"/>
  
  <rect x="100" y="150" width="312" height="40" rx="10" fill="#4C566A"/>
  <rect x="100" y="320" width="312" height="40" rx="10" fill="#4C566A"/>
  
  <text x="50%" y="53%" font-family="monospace" font-weight="bold" font-size="60" fill="#D8DEE9" text-anchor="middle" dominant-baseline="middle">
    FOCUS-<tspan fill="#BF616A" font-weight="bold">R</tspan>EADER
  </text>
  
  <path d="M 250 300 L 290 300" stroke="#BF616A" stroke-width="5" stroke-linecap="round"/>
</svg>
"""

    with open(os.path.join(OUTPUT_DIR, "logo.svg"), "w") as f:
        f.write(svg_content)
    print(f"Generated: {os.path.join(OUTPUT_DIR, 'logo.svg')}")


def generate_png():
    """Generates a PNG approximation for Tkinter/OS usage using Pillow."""
    size = (512, 512)
    img = Image.new("RGBA", size, (0, 0, 0, 0))  # Transparent base
    draw = ImageDraw.Draw(img)

    # 1. Background (Rounded Rect)
    # Draw a rectangle and mask it for rounded corners
    bg_img = Image.new("RGBA", size, (0, 0, 0, 0))
    bg_draw = ImageDraw.Draw(bg_img)
    bg_draw.rounded_rectangle([(0, 0), size], radius=100, fill=COLORS["bg"])
    img.alpha_composite(bg_img)

    # 2. Bars
    draw.rounded_rectangle([(100, 150), (412, 190)], radius=10, fill=COLORS["bar"])
    draw.rounded_rectangle([(100, 320), (412, 360)], radius=10, fill=COLORS["bar"])

    # 3. Text
    # Try to load a monospace font common on Ubuntu
    try:
        # High-res font for 512px image
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 60
        )
    except IOError:
        try:
            font = ImageFont.truetype("arial.ttf", 60)
        except IOError:
            font = ImageFont.load_default()
            print("Warning: Could not load custom font, using default.")

    # Calculate text widths to center manually
    full_w = draw.textlength(TEXT, font=font)
    start_x = (size[0] - full_w) / 2
    y_pos = size[1] / 2 - 30  # Adjust for vertical centering

    # Draw Pre-text
    pre_text = TEXT[:HIGHLIGHT_INDEX]
    draw.text((start_x, y_pos), pre_text, font=font, fill=COLORS["text"])

    # Draw Highlight Char
    pre_w = draw.textlength(pre_text, font=font)
    highlight_char = TEXT[HIGHLIGHT_INDEX]
    draw.text(
        (start_x + pre_w, y_pos), highlight_char, font=font, fill=COLORS["accent"]
    )

    # Draw Post-text
    highlight_w = draw.textlength(highlight_char, font=font)
    post_text = TEXT[HIGHLIGHT_INDEX + 1 :]
    draw.text(
        (start_x + pre_w + highlight_w, y_pos),
        post_text,
        font=font,
        fill=COLORS["text"],
    )

    # 4. Focus Bracket (Simple Line)
    # Center it roughly under the middle
    center_x = size[0] / 2
    draw.line(
        [(center_x - 16, 300), (center_x + 16, 300)], fill=COLORS["accent"], width=5
    )

    # Save
    png_path = os.path.join(OUTPUT_DIR, "logo.png")
    img.save(png_path)
    print(f"Generated: {png_path}")


if __name__ == "__main__":
    generate_svg()
    generate_png()
