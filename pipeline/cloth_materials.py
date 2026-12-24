"""Garment weave mapping and material parameters in the Iris Core."""

# fabric, roughness percentage, UV tile counts
CLOTH = {
    'Blouse_3': ('twill', 62, 24, 24),
    'Sleeves_3': ('twill', 66, 24, 24),
    'Sleeves_5': ('twill', 66, 24, 24),
    'Skirt_3': ('voile', 58, 64, 64),
    'Skirt_6': ('voile', 58, 96, 32),
    'Lining_3': ('voile', 62, 16, 16),
}


def map_names(material):
    fabric, roughness, _, _ = CLOTH[material]
    return f'{fabric}-normal.png', f'{fabric}-roughness-{roughness}.png'
