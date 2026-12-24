"""Skin UV density and PBR parameters for the Iris Core."""
SKIN = {
    'Complexion_0': (16, 16, 0.75, 48),
    'Skin_3': (8, 8, 0.9, 46),
    'Skin_8': (8, 8, 1.0, 46),
}


def map_names(name):
    return 'skin-normal.png', f'skin-roughness-{SKIN[name][3]}.png'
