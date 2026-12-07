#!/usr/bin/env python3
"""
Gerador da Fortaleza-Torre do Sr. Urso (v2) — FTB Evolution 2 (Minecraft 26.1.2 / NeoForge).

Projeto híbrido:
- Fortaleza externa (muralha oca de 3 blocos, 4 torres de canto com telhados de spruce,
  portão monumental com iron bars e pátio aconchegante com colmeias, barris e fogueiras)
- Torre central não-sombria de 9 andares dedicados (1 mod por andar)
- Vãos técnicos dedicados de 3 blocos de altura entre TODOS os 9 andares (0..8 + teto)
- Paredes externas ocas de 3 blocos de espessura (camada externa + duto oco de 1 bloco + camada interna)
  conectadas aos vãos de 3 blocos para passagem oculta de cabos por piso E por parede
- Brasão coroado do Sr. Urso + Coroa Solar inspirada em Barad-dûr + Coluna vertebral de utilidades
- Exportação modular em 3 partes compatíveis com o Building Gadgets 2 (cada módulo < 100.000 blocos)
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

# Grade completa: 55 x 128 x 55 (corredor de 9 blocos entre muralhas e torre central)
DX = 55
DY = 128
DZ = 55
CX = 27
CZ = 27

BlockState = Tuple[str, Tuple[Tuple[str, str], ...]]

# Blocos 100% vanilla MC 26.1.2 (validados contra as referências do usuário)
ALLOWED_BLOCKS = {
    "minecraft:air",
    "minecraft:stone_bricks",
    "minecraft:cracked_stone_bricks",
    "minecraft:mossy_stone_bricks",
    "minecraft:chiseled_stone_bricks",
    "minecraft:polished_andesite",
    "minecraft:andesite",
    "minecraft:calcite",
    "minecraft:smooth_stone",
    "minecraft:stone_brick_stairs",
    "minecraft:stone_brick_slab",
    "minecraft:stone_brick_wall",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_tile_stairs",
    "minecraft:deepslate_tile_slab",
    "minecraft:deepslate_brick_wall",
    "minecraft:dark_prismarine",
    "minecraft:stripped_spruce_log",
    "minecraft:spruce_planks",
    "minecraft:spruce_stairs",
    "minecraft:spruce_slab",
    "minecraft:spruce_fence",
    "minecraft:spruce_trapdoor",
    "minecraft:dark_oak_planks",
    "minecraft:honeycomb_block",
    "minecraft:gold_block",
    "minecraft:cyan_stained_glass",
    "minecraft:cyan_stained_glass_pane",
    "minecraft:orange_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:sea_lantern",
    "minecraft:shroomlight",
    "minecraft:lantern",
    "minecraft:ladder",
    "minecraft:beehive",
    "minecraft:barrel",
    "minecraft:hay_block",
    "minecraft:campfire",
    "minecraft:iron_bars",
    "minecraft:yellow_wall_banner",
}

# Divisão em 3 módulos para respeitar o limite hardcoded de 100.000 blocos do Building Gadgets 2
MODULES: List[Dict[str, object]] = [
    {
        "id": "p1",
        "filename": "parte1_fortaleza_base.json",
        "title": "Parte 1: Fortaleza (Pátio 9b), Keep & Andares 1–2",
        "bg2_name": "Sr. Urso Torre v2 — Parte 1 (Fortaleza Pátio 9b & Andares 1-2)",
        "bounds": (0, 54, 0, 26, 0, 54),  # 55 x 27 x 55 = 81.675
    },
    {
        "id": "p2",
        "filename": "parte2_torre_media.json",
        "title": "Parte 2: Torre Média (Andares 3–6 + Cabos 3–6)",
        "bg2_name": "Sr. Urso Torre v2 — Parte 2 (Torre Média Andares 3-6)",
        "bounds": (13, 41, 27, 70, 13, 41),  # 29 x 44 x 29 = 37.004
    },
    {
        "id": "p3",
        "filename": "parte3_torre_alta_coroa.json",
        "title": "Parte 3: Torre Alta (Andares 7–9) & Coroa Solar",
        "bg2_name": "Sr. Urso Torre v2 — Parte 3 (Andares 7-9 & Coroa Solar)",
        "bounds": (12, 42, 71, 127, 12, 42),  # 31 x 57 x 31 = 54.777
    },
]


def make_state(name: str, **props: str) -> BlockState:
    if name not in ALLOWED_BLOCKS:
        raise ValueError(f"Bloco fora da whitelist: {name}")
    return (name, tuple(sorted(props.items())))


AIR = make_state("minecraft:air")


class VoxelGrid:
    def __init__(self, dx: int = DX, dy: int = DY, dz: int = DZ) -> None:
        self.dx = dx
        self.dy = dy
        self.dz = dz
        self.grid: List[BlockState] = [AIR] * (dx * dy * dz)

    def _idx(self, x: int, y: int, z: int) -> int:
        return x + self.dx * (y + self.dy * z)

    def in_bounds(self, x: int, y: int, z: int) -> bool:
        return 0 <= x < self.dx and 0 <= y < self.dy and 0 <= z < self.dz

    def set(self, x: int, y: int, z: int, state: BlockState) -> None:
        if self.in_bounds(x, y, z):
            self.grid[self._idx(x, y, z)] = state

    def get(self, x: int, y: int, z: int) -> BlockState:
        if not self.in_bounds(x, y, z):
            return AIR
        return self.grid[self._idx(x, y, z)]


# Helpers geométricos de octógonos concêntricos
def in_oct(x: int, z: int, half: int, corner_sum: int) -> bool:
    ax = abs(x - CX)
    az = abs(z - CZ)
    return ax <= half and az <= half and (ax + az) <= corner_sum


def oct_ring(x: int, z: int, half_outer: int, sum_outer: int, half_inner: int, sum_inner: int) -> bool:
    return in_oct(x, z, half_outer, sum_outer) and not in_oct(x, z, half_inner, sum_inner)


def build_tower() -> VoxelGrid:
    """Constrói a Fortaleza-Torre do Sr. Urso (9 andares, paredes ocas 3 blocos, vãos 3h)."""
    g = VoxelGrid()

    STONE = make_state("minecraft:stone_bricks")
    CRACKED = make_state("minecraft:cracked_stone_bricks")
    MOSSY = make_state("minecraft:mossy_stone_bricks")
    CHISELED = make_state("minecraft:chiseled_stone_bricks")
    POL_ANDESITE = make_state("minecraft:polished_andesite")
    ANDESITE = make_state("minecraft:andesite")
    CALCITE = make_state("minecraft:calcite")
    SMOOTH = make_state("minecraft:smooth_stone")
    DEEPSLATE = make_state("minecraft:polished_deepslate")
    DS_BRICKS = make_state("minecraft:deepslate_bricks")
    PRISMARINE = make_state("minecraft:dark_prismarine")
    SPRUCE_LOG = make_state("minecraft:stripped_spruce_log", axis="y")
    SPRUCE = make_state("minecraft:spruce_planks")
    DARK_OAK = make_state("minecraft:dark_oak_planks")
    HONEY = make_state("minecraft:honeycomb_block")
    GOLD = make_state("minecraft:gold_block")
    CYAN_GLASS = make_state("minecraft:cyan_stained_glass")
    ORANGE_GLASS = make_state("minecraft:orange_stained_glass")
    YELLOW_GLASS = make_state("minecraft:yellow_stained_glass")
    SEA_LANTERN = make_state("minecraft:sea_lantern")
    SHROOMLIGHT = make_state("minecraft:shroomlight")
    LANTERN = make_state("minecraft:lantern", hanging="false", waterlogged="false")
    LANTERN_HANG = make_state("minecraft:lantern", hanging="true", waterlogged="false")
    BARREL = make_state("minecraft:barrel", facing="up", open="false")
    HAY = make_state("minecraft:hay_block", axis="y")
    CAMPFIRE = make_state("minecraft:campfire", facing="south", lit="true", signal_fire="false", waterlogged="false")
    TRAPDOOR_TOP = make_state("minecraft:spruce_trapdoor", facing="south", half="top", open="false", powered="false", waterlogged="false")

    FENCE = make_state(
        "minecraft:spruce_fence",
        east="false",
        north="false",
        south="false",
        waterlogged="false",
        west="false",
    )
    SB_WALL = make_state(
        "minecraft:stone_brick_wall",
        east="none",
        north="none",
        south="none",
        up="true",
        waterlogged="false",
        west="none",
    )
    DS_WALL = make_state(
        "minecraft:deepslate_brick_wall",
        east="none",
        north="none",
        south="none",
        up="true",
        waterlogged="false",
        west="none",
    )
    PANE_NS = make_state(
        "minecraft:cyan_stained_glass_pane",
        east="false",
        north="true",
        south="true",
        waterlogged="false",
        west="false",
    )
    PANE_EW = make_state(
        "minecraft:cyan_stained_glass_pane",
        east="true",
        north="false",
        south="false",
        waterlogged="false",
        west="true",
    )
    IRON_BARS_EW = make_state(
        "minecraft:iron_bars",
        east="true",
        north="false",
        south="false",
        waterlogged="false",
        west="true",
    )

    def stair(mat: str, facing: str, half: str = "bottom", shape: str = "straight") -> BlockState:
        return make_state(mat, facing=facing, half=half, shape=shape, waterlogged="false")

    def slab(mat: str, stype: str = "bottom") -> BlockState:
        return make_state(mat, type=stype, waterlogged="false")

    def banner(facing: str) -> BlockState:
        return make_state("minecraft:yellow_wall_banner", facing=facing)

    def wall_stone(x: int, y: int, z: int) -> BlockState:
        h = (x * 13 + y * 29 + z * 43) % 19
        if y <= 2 and h < 4:
            return MOSSY
        if h < 3:
            return CRACKED
        if h == 5:
            return ANDESITE
        if h == 8:
            return POL_ANDESITE
        return STONE

    def floor_pattern(x: int, z: int, edge_mat: BlockState = DEEPSLATE, center_mat: BlockState = SPRUCE) -> BlockState:
        ax = abs(x - CX)
        az = abs(z - CZ)
        if ax == 0 or az == 0:
            return POL_ANDESITE
        if (ax + az) % 4 == 0:
            return CALCITE
        if ax % 2 == 0 and az % 2 == 0:
            return edge_mat
        return center_mat

    # =========================================================================
    # PARTE 1: FORTALEZA EXTERNA (PÁTIO 9 BLOCOS), KEEP & ANDARES 1-2 (Y=0..26)
    # =========================================================================

    # 1A. Piso do pátio interno da fortaleza (Y=0, x=2..52, z=2..52)
    for x in range(2, 53):
        for z in range(2, 53):
            d = max(abs(x - CX), abs(z - CZ))
            if 17 <= d <= 19:
                g.set(x, 0, z, POL_ANDESITE if d == 18 else STONE)
            else:
                g.set(x, 0, z, wall_stone(x, 0, z))

    # Postes de iluminação nos 4 cantos do corredor do pátio (d=16)
    for lx in (CX - 16, CX + 16):
        for lz in (CZ - 16, CZ + 16):
            g.set(lx, 1, lz, DEEPSLATE)
            g.set(lx, 2, lz, SB_WALL)
            g.set(lx, 3, lz, LANTERN)

    # Caminho real dourado do portão frontal (z=0..13, x=25..29) até a escada do Keep
    for z in range(0, 14):
        for x in range(25, 30):
            g.set(x, 0, z, CALCITE if x in (25, 29) else (GOLD if (x == 27 and z % 2 == 0) else POL_ANDESITE))

    # 1B. Muralha Externa Oca de 3 Blocos (x=2..52, z=2..52, Y=0..13)
    #     d_max = max(|x-27|, |z-27|):
    #     d=25 -> casca externa | d=24 -> DUTO OCO PARA CABOS (AIR) | d=23 -> casca interna
    #     Espaço livre até o Keep (d=13): d=14..22 -> 9 BLOCOS LIVRES em cada lado!
    for x in range(2, 53):
        for z in range(2, 53):
            d = max(abs(x - CX), abs(z - CZ))
            if d not in (23, 24, 25):
                continue
            g.set(x, 0, z, DEEPSLATE if d == 25 else SMOOTH)
            for y in range(1, 11):
                is_corner = abs(x - CX) >= 19 and abs(z - CZ) >= 19
                if d == 24:
                    g.set(x, y, z, DEEPSLATE if is_corner else AIR)
                elif d == 25:
                    if y == 1:
                        g.set(x, y, z, DEEPSLATE)
                    elif y == 6:
                        g.set(x, y, z, POL_ANDESITE)
                    elif y == 10:
                        g.set(x, y, z, DS_BRICKS if (x + z) % 2 == 0 else POL_ANDESITE)
                    else:
                        g.set(x, y, z, wall_stone(x, y, z))
                else:
                    if y in (1, 2) and (x + z) % 6 == 0 and not is_corner:
                        g.set(x, y, z, AIR)
                    else:
                        g.set(x, y, z, POL_ANDESITE if y == 6 else wall_stone(x, y, z))

            g.set(x, 11, z, AIR if d == 24 else (DEEPSLATE if d == 25 else SPRUCE))
            if d == 24:
                g.set(x, 11, z, SPRUCE if (x + z) % 4 != 0 else TRAPDOOR_TOP)
            if d == 25:
                if (x + z) % 2 == 0:
                    g.set(x, 12, z, STONE)
                    g.set(x, 13, z, slab("minecraft:stone_brick_slab", "bottom"))
                else:
                    g.set(x, 12, z, SB_WALL)
            elif d == 23:
                g.set(x, 12, z, FENCE if (x + z) % 3 == 0 else AIR)

    # Estandartes amarelos do Sr. Urso pendurados na face externa das muralhas
    for b_pos in (14, 20, 34, 40):
        g.set(b_pos, 9, 1, banner("north"))
        g.set(b_pos, 9, 53, banner("south"))
        g.set(1, 9, b_pos, banner("west"))
        g.set(53, 9, b_pos, banner("east"))

    # 1C. 4 Torres de Canto Chanfradas (9x9 nos 4 cantos, Y=0..26, telhado pontudo de spruce)
    corner_centers = [(5, 5), (49, 5), (5, 49), (49, 49)]
    for tcx, tcz in corner_centers:
        for y in range(0, 20):
            for x in range(tcx - 4, tcx + 5):
                for z in range(tcz - 4, tcz + 5):
                    dx_c = abs(x - tcx)
                    dz_c = abs(z - tcz)
                    if dx_c + dz_c > 6:
                        continue
                    on_wall = dx_c == 4 or dz_c == 4 or (dx_c + dz_c == 6)
                    if y in (0, 11, 18):
                        g.set(x, y, z, DEEPSLATE if on_wall else SPRUCE)
                    elif on_wall:
                        if y in (1, 10, 19):
                            g.set(x, y, z, DEEPSLATE)
                        elif y in (6, 14, 15) and (x == tcx or z == tcz):
                            g.set(x, y, z, PANE_EW if (z == tcz - 4 or z == tcz + 4) else PANE_NS)
                        elif y in (12, 13) and (x == tcx or z == tcz):
                            g.set(x, y, z, AIR)
                        else:
                            g.set(x, y, z, POL_ANDESITE if y % 5 == 0 else wall_stone(x, y, z))
                    else:
                        g.set(x, y, z, AIR)
            if 1 <= y <= 17:
                g.set(tcx, y, tcz, AIR)
                g.set(tcx, y, tcz + 2, make_state("minecraft:ladder", facing="north", waterlogged="false"))
                g.set(tcx, y, tcz + 3, STONE)
            if y == 12:
                for lx, lz in [(tcx - 4, tcz), (tcx + 4, tcz), (tcx, tcz - 4), (tcx, tcz + 4)]:
                    g.set(lx, 14, lz, LANTERN)

        for ry_off, rad in [(20, 4), (21, 4), (22, 3), (23, 2), (24, 1)]:
            for x in range(tcx - rad, tcx + rad + 1):
                for z in range(tcz - rad, tcz + rad + 1):
                    dx_c = abs(x - tcx)
                    dz_c = abs(z - tcz)
                    if rad == 4 and dx_c + dz_c > 6:
                        continue
                    on_roof_edge = dx_c == rad or dz_c == rad or (rad == 4 and dx_c + dz_c == 6)
                    if on_roof_edge:
                        if ry_off == 20:
                            g.set(x, ry_off, z, DARK_OAK)
                        elif dx_c == rad and dz_c == rad:
                            g.set(x, ry_off, z, SPRUCE)
                        elif z == tcz - rad:
                            g.set(x, ry_off, z, stair("minecraft:spruce_stairs", "south"))
                        elif z == tcz + rad:
                            g.set(x, ry_off, z, stair("minecraft:spruce_stairs", "north"))
                        elif x == tcx - rad:
                            g.set(x, ry_off, z, stair("minecraft:spruce_stairs", "east"))
                        elif x == tcx + rad:
                            g.set(x, ry_off, z, stair("minecraft:spruce_stairs", "west"))
                        else:
                            g.set(x, ry_off, z, SPRUCE)
                    elif ry_off == 20:
                        g.set(x, ry_off, z, AIR)
        g.set(tcx, 25, tcz, GOLD)
        g.set(tcx, 26, tcz, LANTERN)

    # 1D. Portão Monumental Frontal na Muralha (z=1..4, x=22..32, Y=0..17)
    for y in range(1, 16):
        for z in range(1, 5):
            for x in range(22, 33):
                is_pillar = x in (22, 23, 31, 32)
                if is_pillar:
                    g.set(x, y, z, DEEPSLATE if (x in (22, 32) or y in (1, 8, 14)) else STONE)
                else:
                    if y <= 7 and 24 <= x <= 30:
                        if y == 7 and x in (24, 30):
                            g.set(x, y, z, DEEPSLATE)
                        elif y in (6, 7) and z == 2 and 25 <= x <= 29:
                            g.set(x, y, z, IRON_BARS_EW)
                        else:
                            g.set(x, y, z, AIR)
                    elif y == 8:
                        g.set(x, y, z, CHISELED if z == 1 else DEEPSLATE)
                    elif y <= 13:
                        if z in (1, 4):
                            g.set(x, y, z, GOLD if (y == 11 and 26 <= x <= 28) else STONE)
                        else:
                            g.set(x, y, z, AIR)
    for px in (23, 31):
        g.set(px, 16, 1, STONE)
        g.set(px, 17, 1, GOLD)
        g.set(px, 5, 0, LANTERN)
    g.set(24, 11, 0, banner("north"))
    g.set(30, 11, 0, banner("north"))

    # 1E. Pátio Aconchegante do Sr. Urso (encostado nas muralhas E/W, deixando corredor amplo!)
    for side_x in (5, 49):
        g.set(side_x, 1, 27, CAMPFIRE)
        g.set(side_x, 1, 25, BARREL)
        g.set(side_x, 1, 26, BARREL)
        g.set(side_x, 1, 29, HONEY)
        g.set(side_x, 2, 29, make_state("minecraft:beehive", facing="east" if side_x == 5 else "west", honey_level="0"))
        g.set(side_x, 1, 30, HAY)
        g.set(side_x + (1 if side_x == 5 else -1), 1, 30, HAY)
        for tz in range(24, 31):
            g.set(side_x, 4, tz, slab("minecraft:spruce_slab", "top"))
        for tz in (24, 30):
            for ty in range(1, 4):
                g.set(side_x, ty, tz, FENCE)
        g.set(side_x, 3, 27, LANTERN_HANG)

    # 1F. KEEP CENTRAL COM PAREDES OCAS DE 3 BLOCOS (x=14..40, z=14..40, Y=0..26)
    keep_floors = {4, 16}
    keep_ceils = {12, 23}
    keep_plenums = {1, 2, 3, 13, 14, 15, 24, 25, 26}

    for y in range(0, 27):
        for x in range(14, 41):
            for z in range(14, 41):
                ax = abs(x - CX)
                az = abs(z - CZ)
                d = max(ax, az)
                is_corner = ax >= 11 and az >= 11

                if y == 0:
                    g.set(x, y, z, DEEPSLATE if d == 13 else SMOOTH)
                    continue

                if d == 13:
                    # Casca externa do Keep
                    if y in (4, 12, 16, 23):
                        g.set(x, y, z, DEEPSLATE)
                    elif y in (13, 14, 15):
                        g.set(x, y, z, (GOLD if (x + z) % 2 == 0 else HONEY) if y == 14 else DEEPSLATE)
                    elif y in (24, 25, 26):
                        # Ameias superiores do Keep
                        if y == 24:
                            g.set(x, y, z, STONE)
                        elif y == 25:
                            g.set(x, y, z, STONE if (x + z) % 2 == 0 else SB_WALL)
                        else:
                            g.set(x, y, z, slab("minecraft:stone_brick_slab", "bottom") if (x + z) % 2 == 0 else AIR)
                    elif ax in (7, 13) or az in (7, 13):
                        g.set(x, y, z, DEEPSLATE)
                    elif ax in (6, 8) or az in (6, 8):
                        g.set(x, y, z, CALCITE if y % 2 == 0 else wall_stone(x, y, z))
                    else:
                        g.set(x, y, z, wall_stone(x, y, z))

                elif d == 12:
                    # Duto vertical & horizontal oco dentro da parede do Keep!
                    if y >= 24:
                        # Passadiço no topo do Keep em Y=24 (trapdoor p/ inspeção), ar em Y=25..26
                        g.set(x, y, z, TRAPDOOR_TOP if (y == 24 and (x + z) % 3 == 0) else (SPRUCE if y == 24 else AIR))
                    elif is_corner:
                        g.set(x, y, z, DEEPSLATE)
                    else:
                        g.set(x, y, z, AIR)  # Aberto inclusive através das lajes Y=4,12,16,23 para subir cabos!

                elif d == 11:
                    # Casca interna do Keep
                    if y in (4, 12, 16, 23):
                        g.set(x, y, z, DEEPSLATE)
                    elif y in keep_plenums:
                        if y >= 24:
                            g.set(x, y, z, AIR)
                        # No Porão 0 e Cabos 1, abre arcos na casca interna para puxar cabos da parede para o piso!
                        elif min(ax, az) in (2, 3, 4, 7, 8):
                            g.set(x, y, z, AIR)
                        else:
                            g.set(x, y, z, DEEPSLATE)
                    else:
                        g.set(x, y, z, SPRUCE_LOG if is_corner else (POL_ANDESITE if y in (5, 17) else wall_stone(x, y, z)))

                else:
                    # Interior do Keep (21x21)
                    if y in keep_floors:
                        g.set(x, y, z, floor_pattern(x, z))
                    elif y in keep_ceils:
                        if y == 23 and not in_oct(x, z, 11, 17):
                            g.set(x, y, z, DEEPSLATE)
                        else:
                            g.set(x, y, z, SMOOTH)
                    else:
                        g.set(x, y, z, AIR)

        # Pilares internos nos 4 quadrantes dos andares e porão do Keep
        if 1 <= y <= 22:
            for px in (20, 34):
                for pz in (20, 34):
                    if y not in keep_floors and y not in keep_ceils:
                        g.set(px, y, pz, SPRUCE_LOG if y not in keep_plenums else DEEPSLATE)
                        if y in (9, 20):
                            g.set(px, y, pz + (1 if pz == 20 else -1), LANTERN_HANG)

    # Escada monumental externa do pátio para o Portal do Keep (z=11..14, x=24..30, Y=1..4)
    for y_step, z_s in [(1, 11), (2, 12), (3, 13), (4, 14)]:
        for x in range(25, 30):
            g.set(x, y_step, z_s, stair("minecraft:stone_brick_stairs", "south") if y_step < 4 else POL_ANDESITE)
            for zb in range(z_s + 1, 15):
                g.set(x, y_step, zb, STONE)
        for bx in (24, 30):
            g.set(bx, y_step, z_s, DEEPSLATE)
            if y_step == 1:
                g.set(bx, 2, z_s, SB_WALL)
                g.set(bx, 3, z_s, LANTERN)

    # Portal Monumental de Entrada do Keep (atravessando os 3 blocos de parede z=14..16, x=25..29, Y=5..10)
    for x in range(24, 31):
        for y in range(5, 11):
            for z in (14, 15, 16):
                if 25 <= x <= 29 and y <= 9:
                    if y == 9 and x in (25, 29):
                        g.set(x, y, z, DEEPSLATE)
                    else:
                        g.set(x, y, z, AIR)
                else:
                    g.set(x, y, z, GOLD if (y == 10 and x == 27) else DEEPSLATE)

    # Janelas emolduradas no Keep (atravessando parede de 3 blocos sem vazar a cavidade!)
    def frame_rect_window_z(x0: int, x1: int, y0: int, y1: int, z_out: int, z_mid: int, z_in: int) -> None:
        for wx in range(x0 - 1, x1 + 2):
            for wy in range(y0 - 1, y1 + 2):
                is_open = (x0 <= wx <= x1) and (y0 <= wy <= y1)
                if is_open:
                    g.set(wx, wy, z_out, AIR)
                    g.set(wx, wy, z_mid, PANE_EW)
                    g.set(wx, wy, z_in, AIR)
                else:
                    g.set(wx, wy, z_out, DEEPSLATE)
                    g.set(wx, wy, z_mid, DEEPSLATE)
                    g.set(wx, wy, z_in, DEEPSLATE)

    def frame_rect_window_x(z0: int, z1: int, y0: int, y1: int, x_out: int, x_mid: int, x_in: int) -> None:
        for wz in range(z0 - 1, z1 + 2):
            for wy in range(y0 - 1, y1 + 2):
                is_open = (z0 <= wz <= z1) and (y0 <= wy <= y1)
                if is_open:
                    g.set(x_out, wy, wz, AIR)
                    g.set(x_mid, wy, wz, PANE_NS)
                    g.set(x_in, wy, wz, AIR)
                else:
                    g.set(x_out, wy, wz, DEEPSLATE)
                    g.set(x_mid, wy, wz, DEEPSLATE)
                    g.set(x_in, wy, wz, DEEPSLATE)

    for (y0, y1) in [(6, 9), (18, 21)]:
        for (w0, w1) in [(18, 21), (33, 36)]:
            frame_rect_window_z(w0, w1, y0, y1, 14, 15, 16)
            frame_rect_window_z(w0, w1, y0, y1, 40, 39, 38)
            frame_rect_window_x(w0, w1, y0, y1, 14, 15, 16)
            frame_rect_window_x(w0, w1, y0, y1, 40, 39, 38)
        frame_rect_window_z(25, 29, y0, y1, 40, 39, 38)
        frame_rect_window_x(25, 29, y0, y1, 14, 15, 16)
        frame_rect_window_x(25, 29, y0, y1, 40, 39, 38)

    # 1G. BRASÃO COROADO DO SR. URSO NA FACHADA DO KEEP (z=13, x=23..31, Y=13..21)
    crest_pixel = {
        21: "..G.G.G..",
        20: "DSGGGGGSD",
        19: "DSSSSSSSD",
        18: ".SLSSSLS.",
        17: ".SSCCCSS.",
        16: ".SSCDCSS.",
        15: "..SCCCS..",
        14: "..SHHHS..",
        13: "..PPPPP..",
    }
    char_map = {
        "G": GOLD,
        "D": DARK_OAK,
        "S": SPRUCE,
        "C": CALCITE,
        "L": SEA_LANTERN,
        "H": HONEY,
        "P": DEEPSLATE,
    }
    for cy, row in crest_pixel.items():
        assert len(row) == 9
        for i, ch in enumerate(row):
            if ch != ".":
                g.set(23 + i, cy, 13, char_map[ch])
                g.set(23 + i, cy, 14, DEEPSLATE)

    # =========================================================================
    # PARTE 2: TORRE MÉDIA — ANDARES 3, 4, 5, 6 COM PAREDES OCAS DE 3 BLOCOS (Y=27..70)
    # =========================================================================
    # Octógono 25x25:
    #   S_out (half=12, sum=19) -> casca externa
    #   S_cav (half=11, sum=17) -> DUTO OCO DE 1 BLOCO (AIR)
    #   S_in  (half=10, sum=15) -> casca interna
    #   S_room(half=9,  sum=13) -> sala 19x19 utilizável

    # 4 Arcobotantes (Flying Buttresses) nos 4 cantos do Keep subindo do Y=25..26 (Parte 1)
    # até Y=27..38 (Parte 2) mantendo tudo estritamente dentro de x=14..40, z=14..40!
    for sx in (-1, 1):
        for sz in (-1, 1):
            for step in range(14):  # Y = 25..38
                by = 25 + step
                b_off = 13 - (step // 3)
                bx = CX + sx * b_off
                bz = CZ + sz * b_off
                blk = GOLD if step == 13 else (PRISMARINE if step % 3 == 0 else DEEPSLATE)
                g.set(bx, by, bz, blk)
                g.set(bx - sx, by, bz, DS_BRICKS if step < 12 else PRISMARINE)
                g.set(bx, by, bz - sz, DS_BRICKS if step < 12 else PRISMARINE)
                if by in (25, 29, 34) and step < 12:
                    g.set(bx, by + 1, bz, LANTERN)

    mid_floors = {27, 38, 49, 60}
    mid_ceils = {34, 45, 56, 67}
    mid_plenums = {35, 36, 37, 46, 47, 48, 57, 58, 59, 68, 69, 70}

    for y in range(27, 71):
        is_taper = y >= 68
        for x in range(15, 40):
            for z in range(15, 40):
                ax = abs(x - CX)
                az = abs(z - CZ)
                in_out = in_oct(x, z, 12, 19)
                in_cav = in_oct(x, z, 11, 17)
                in_in = in_oct(x, z, 10, 15)
                in_room = in_oct(x, z, 9, 13)
                if not in_out:
                    continue

                is_diag_pillar = (ax + az) >= 17 and not (ax <= 6 or az <= 6)

                if in_out and not in_cav:
                    # Casca externa (Torre Média)
                    if is_taper:
                        if y == 68 and (x + z) % 2 == 0:
                            g.set(x, y, z, PRISMARINE)
                        elif y >= 69 and not in_oct(x, z, 11, 17):
                            continue
                        else:
                            g.set(x, y, z, DEEPSLATE)
                    elif y in mid_floors or y in mid_ceils:
                        g.set(x, y, z, DEEPSLATE)
                    elif y in mid_plenums:
                        if y == 58:
                            g.set(x, y, z, GOLD if (x + z) % 2 == 0 else HONEY)  # Faixa Productive Bees no Andar 5!
                        else:
                            g.set(x, y, z, PRISMARINE if y % 2 == 1 else DEEPSLATE)
                    elif ax in (4, 12) or az in (4, 12) or (ax + az == 19):
                        # Nervuras verticais modernas não-sombrias
                        g.set(x, y, z, DEEPSLATE if (ax + az != 19) else PRISMARINE)
                    elif 49 <= y <= 55 and (x + z) % 5 == 0:
                        g.set(x, y, z, HONEY)  # Toque mel na fachada do andar das fazendas
                    else:
                        g.set(x, y, z, CALCITE if y % 3 == 0 and (ax == 5 or az == 5) else wall_stone(x, y, z))

                elif in_cav and not in_in:
                    # Duto oco dentro das paredes externas!
                    if is_diag_pillar and y not in mid_plenums:
                        g.set(x, y, z, DEEPSLATE)
                    else:
                        g.set(x, y, z, AIR)

                elif in_in and not in_room:
                    # Casca interna (Torre Média)
                    if y in mid_floors or y in mid_ceils:
                        g.set(x, y, z, DEEPSLATE)
                    elif y in mid_plenums:
                        # Aberturas da casca interna nos vãos 3h para conectar cabos da parede ao plenum!
                        if ax in (2, 3, 6, 7) or az in (2, 3, 6, 7):
                            g.set(x, y, z, AIR)
                        else:
                            g.set(x, y, z, DEEPSLATE)
                    elif 50 <= y <= 55 and (ax == 3 or az == 3):
                        g.set(x, y, z, HONEY)
                    else:
                        g.set(x, y, z, POL_ANDESITE if y in (28, 39, 50, 61) else wall_stone(x, y, z))

                else:
                    # Sala útil 19x19
                    if y in mid_floors:
                        g.set(x, y, z, floor_pattern(x, z, edge_mat=PRISMARINE if y == 60 else DEEPSLATE))
                    elif y in mid_ceils:
                        g.set(x, y, z, SMOOTH)
                    else:
                        g.set(x, y, z, AIR)

        # Pilares internos elegantes nos andares médios + lanternas
        if 28 <= y <= 66 and y not in mid_floors and y not in mid_ceils:
            for px in (CX - 5, CX + 5):
                for pz in (CZ - 5, CZ + 5):
                    g.set(px, y, pz, SPRUCE_LOG if y not in mid_plenums else DEEPSLATE)
                    if y in (32, 43, 54, 65):
                        g.set(px, y, pz + (1 if pz < CZ else -1), LANTERN_HANG)

    # Janelas emolduradas na Torre Média (N, S, E, W) em cada um dos 4 andares (3..6)
    for y_base in (29, 40, 51, 62):
        # Norte (z=15..17) e Sul (z=37..39)
        frame_rect_window_z(CX - 2, CX + 2, y_base, y_base + 3, 15, 16, 17)
        frame_rect_window_z(CX - 2, CX + 2, y_base, y_base + 3, 39, 38, 37)
        # Oeste (x=15..17) e Leste (x=37..39)
        frame_rect_window_x(CZ - 2, CZ + 2, y_base, y_base + 3, 15, 16, 17)
        frame_rect_window_x(CZ - 2, CZ + 2, y_base, y_base + 3, 39, 38, 37)

    # =========================================================================
    # PARTE 3: TORRE ALTA (ANDARES 7, 8, 9 — PAREDES OCAS 3 BLOCOS) & COROA SOLAR (Y=71..127)
    # =========================================================================
    up_floors = {71, 82, 93}
    up_ceils = {78, 89, 100}
    up_plenums = {79, 80, 81, 90, 91, 92}

    for y in range(71, 101):
        is_obs = 94 <= y <= 99
        for x in range(16, 39):
            for z in range(16, 39):
                ax = abs(x - CX)
                az = abs(z - CZ)
                in_out = in_oct(x, z, 11, 17)
                in_cav = in_oct(x, z, 10, 15)
                in_in = in_oct(x, z, 9, 13)
                in_room = in_oct(x, z, 8, 11)
                if not in_out:
                    continue

                is_diag_pillar = (ax + az) >= 15 and not (ax <= 5 or az <= 5)

                if in_out and not in_cav:
                    if y in up_floors or y in up_ceils:
                        g.set(x, y, z, DEEPSLATE)
                    elif y in up_plenums:
                        g.set(x, y, z, (GOLD if (x + z) % 2 == 0 else HONEY) if y in (80, 91) else PRISMARINE)
                    elif is_obs:
                        if ax in (0, 6, 11) or az in (0, 6, 11) or ax + az == 17:
                            g.set(x, y, z, PRISMARINE if y % 2 == 0 else DEEPSLATE)
                        else:
                            g.set(x, y, z, CYAN_GLASS)
                    elif ax in (4, 11) or az in (4, 11) or (ax + az == 17):
                        g.set(x, y, z, PRISMARINE if ax + az == 17 else DEEPSLATE)
                    else:
                        g.set(x, y, z, CALCITE if y % 2 == 0 and (ax in (5, 6) or az in (5, 6)) else DS_BRICKS)

                elif in_cav and not in_in:
                    if is_obs:
                        # No Observatório panorâmico, cavidade livre nas colunas cardinais, vidro livre para visão!
                        g.set(x, y, z, AIR)
                    elif is_diag_pillar and y not in up_plenums:
                        g.set(x, y, z, DEEPSLATE)
                    else:
                        g.set(x, y, z, AIR)

                elif in_in and not in_room:
                    if y in up_floors or y in up_ceils:
                        g.set(x, y, z, DEEPSLATE)
                    elif y in up_plenums:
                        if ax in (2, 3, 5, 6) or az in (2, 3, 5, 6):
                            g.set(x, y, z, AIR)
                        else:
                            g.set(x, y, z, DEEPSLATE)
                    elif is_obs:
                        if ax in (0, 6, 9) or az in (0, 6, 9) or ax + az == 13:
                            g.set(x, y, z, PRISMARINE)
                        else:
                            g.set(x, y, z, AIR)
                    else:
                        g.set(x, y, z, CALCITE if y % 3 == 0 else wall_stone(x, y, z))

                else:
                    if y in up_floors:
                        g.set(x, y, z, floor_pattern(x, z, edge_mat=PRISMARINE, center_mat=CALCITE if y == 93 else SPRUCE))
                    elif y in up_ceils:
                        g.set(x, y, z, CALCITE if y == 100 else SMOOTH)
                    else:
                        g.set(x, y, z, AIR)

    # Janelas emolduradas nos Andares 7 e 8
    for y_base in (73, 84):
        frame_rect_window_z(CX - 2, CX + 2, y_base, y_base + 3, 16, 17, 18)
        frame_rect_window_z(CX - 2, CX + 2, y_base, y_base + 3, 38, 37, 36)
        frame_rect_window_x(CZ - 2, CZ + 2, y_base, y_base + 3, 16, 17, 18)
        frame_rect_window_x(CZ - 2, CZ + 2, y_base, y_base + 3, 38, 37, 36)

    # 4 Sacadas em balanço no Salão Arcano (Andar 7, Y=71..73, estritamente dentro de x=12..42, z=12..42!)
    balcony_dirs = [
        (0, -1, 16, "south"),
        (0, 1, 38, "north"),
        (-1, 0, 16, "east"),
        (1, 0, 38, "west"),
    ]
    for dx_b, dz_b, edge_c, _ in balcony_dirs:
        if dz_b != 0:
            for w in range(CX - 2, CX + 3):
                for depth in (1, 2, 3):
                    bz = edge_c + dz_b * depth
                    g.set(w, 71, bz, PRISMARINE if depth == 3 else CALCITE)
                    if depth == 3 or abs(w - CX) == 2:
                        g.set(w, 72, bz, DS_WALL)
                    if depth == 3 and abs(w - CX) == 2:
                        g.set(w, 73, bz, LANTERN)
            # Abertura de acesso para a sacada
            for w in range(CX - 1, CX + 2):
                for bz in (edge_c, edge_c - dz_b, edge_c - 2 * dz_b):
                    for by in (72, 73, 74):
                        g.set(w, by, bz, AIR)
        else:
            for w in range(CZ - 2, CZ + 3):
                for depth in (1, 2, 3):
                    bx = edge_c + dx_b * depth
                    g.set(bx, 71, w, PRISMARINE if depth == 3 else CALCITE)
                    if depth == 3 or abs(w - CZ) == 2:
                        g.set(bx, 72, w, DS_WALL)
                    if depth == 3 and abs(w - CZ) == 2:
                        g.set(bx, 73, w, LANTERN)
            for w in range(CZ - 1, CZ + 2):
                for bx in (edge_c, edge_c - dx_b, edge_c - 2 * dx_b):
                    for by in (72, 73, 74):
                        g.set(bx, by, w, AIR)

    # Passarela panorâmica externa ao redor do Observatório (Y=93..94, dentro de x=14..40)
    for x in range(14, 41):
        for z in range(14, 41):
            if oct_ring(x, z, 13, 20, 11, 17):
                g.set(x, 93, z, PRISMARINE if (x + z) % 2 == 0 else DEEPSLATE)
                if not in_oct(x, z, 12, 18):
                    g.set(x, 94, z, DS_WALL if (x + z) % 2 == 0 else GOLD)
                else:
                    g.set(x, 94, z, AIR)

    # Terraço expandido no topo do Observatório (Y=100, cobrindo coroa 25x25)
    for x in range(15, 40):
        for z in range(15, 40):
            if in_oct(x, z, 12, 19):
                g.set(x, 100, z, DEEPSLATE if not in_oct(x, z, 10, 15) else floor_pattern(x, z, PRISMARINE, SMOOTH))

    # =========================================================================
    # COROA SOLAR DO SR. URSO — SILHUETA BARAD-DÛR NÃO-SOMBRIA (Y=101..127)
    # =========================================================================
    for y in range(101, 105):
        for x in range(15, 40):
            for z in range(15, 40):
                if oct_ring(x, z, 12, 19, 11, 17):
                    if y == 102:
                        g.set(x, y, z, GOLD if (x + z) % 2 == 0 else HONEY)
                    elif y == 103:
                        g.set(x, y, z, PRISMARINE)
                    elif y == 104:
                        g.set(x, y, z, DS_WALL if (x + z) % 2 == 0 else AIR)
                    else:
                        g.set(x, y, z, DEEPSLATE)

    # Pináculos góticos N/S (deixando Leste e Oeste livres para os Chifres Gêmeos)
    pinnacles = [
        (CX, CZ - 12, 6),
        (CX, CZ + 12, 6),
        (CX - 6, CZ - 12, 4),
        (CX + 6, CZ - 12, 4),
        (CX - 6, CZ + 12, 4),
        (CX + 6, CZ + 12, 4),
    ]
    for px, pz, p_h in pinnacles:
        for dy_p in range(1, p_h + 1):
            g.set(px, 103 + dy_p, pz, GOLD if dy_p == p_h else (DEEPSLATE if dy_p % 2 == 1 else DS_BRICKS))

    # Chifres Gêmeos Monumentais (Oeste e Leste, Y=102..127, dentro de x=8..36!)
    horn_profile = {
        102: (10, 12, 2),
        103: (10, 13, 2),
        104: (11, 13, 2),
        105: (11, 14, 2),
        106: (11, 14, 2),
        107: (12, 14, 2),
        108: (12, 14, 2),
        109: (12, 14, 1),
        110: (12, 14, 1),
        111: (11, 13, 1),
        112: (11, 13, 1),
        113: (11, 13, 1),
        114: (10, 12, 1),
        115: (10, 12, 1),
        116: (10, 12, 1),
        117: (9, 11, 1),
        118: (9, 11, 1),
        119: (9, 10, 1),
        120: (8, 10, 1),
        121: (8, 10, 0),
        122: (8, 9, 0),
        123: (7, 9, 0),
        124: (7, 8, 0),
        125: (7, 8, 0),
        126: (7, 7, 0),
        127: (7, 7, 0),
    }
    for side in (-1, 1):
        for y, (d_in, d_out, zh) in horn_profile.items():
            for d in range(d_in, d_out + 1):
                hx = CX + side * d
                for dz_off in range(-zh, zh + 1):
                    hz = CZ + dz_off
                    if y == 127:
                        blk = GOLD
                    elif y == 126:
                        blk = HONEY
                    elif d == d_in and dz_off == 0 and y in (106, 110, 114, 118, 122, 125):
                        blk = SEA_LANTERN
                    elif d == d_out and y % 3 == 0:
                        blk = PRISMARINE
                    elif d == d_in and y % 2 == 0:
                        blk = DS_BRICKS
                    else:
                        blk = DEEPSLATE
                    g.set(hx, y, hz, blk)
        # Esporões internos dentados (visual épico) em Y=107..111
        for dy_b, bx_off in [(107, 10), (108, 10), (109, 9), (110, 9), (111, 8)]:
            g.set(CX + side * bx_off, dy_b, CZ, GOLD if dy_b == 111 else DEEPSLATE)

    # Núcleo Estelar Flutuante Dourado-Ciano (centrado em X=22, Y=114.5, Z=22)
    core_cy = 114.5
    for y in range(109, 121):
        for x in range(CX - 5, CX + 6):
            for z in range(CZ - 5, CZ + 6):
                dist2 = (x - CX) ** 2 + (y - core_cy) ** 2 + (z - CZ) ** 2
                if dist2 <= 3.0:
                    g.set(x, y, z, SHROOMLIGHT if (x + y + z) % 2 == 0 else GOLD)
                elif dist2 <= 7.8:
                    if x == CX and z == CZ:
                        g.set(x, y, z, HONEY)
                    elif (x + y + z) % 3 == 0:
                        g.set(x, y, z, YELLOW_GLASS)
                    else:
                        g.set(x, y, z, ORANGE_GLASS)
    # Anel orbital ciano inclinado ao redor do núcleo
    for x in range(CX - 5, CX + 6):
        for z in range(CZ - 5, CZ + 6):
            r2 = (x - CX) ** 2 + (z - CZ) ** 2
            if 15.0 <= r2 <= 22.5:
                ry = 115 if (x - CX) > 0 else 114
                if (abs(x - CX) == 4 and z == CZ) or (x == CX and abs(z - CZ) == 4):
                    g.set(x, ry, z, SEA_LANTERN)
                else:
                    g.set(x, ry, z, CYAN_GLASS)

    # =========================================================================
    # COLUNA VERTEBRAL DE UTILIDADES & ELEVADOR (x=25..29, z=32..35, Y=1..99)
    # =========================================================================
    all_floors = {4, 16, 27, 38, 49, 60, 71, 82, 93}
    all_ceils = {12, 23, 34, 45, 56, 67, 78, 89}
    all_plenums = {
        1, 2, 3, 13, 14, 15, 24, 25, 26,
        35, 36, 37, 46, 47, 48, 57, 58, 59,
        68, 69, 70, 79, 80, 81, 90, 91, 92,
    }
    ladder_north = make_state("minecraft:ladder", facing="north", waterlogged="false")

    for y in range(1, 100):
        for bx in (26, 27, 28):
            g.set(bx, y, 35, DEEPSLATE if bx != 27 else CHISELED)
        g.set(27, y, 34, ladder_north)
        # Dutos verticais abertos (x=26 Energia/ME, x=28 Fluidos/Itens em z=33)
        g.set(26, y, 33, AIR)
        g.set(28, y, 33, AIR)

        if y in all_floors:
            g.set(27, y, 33, GOLD)
            g.set(25, y, 33, CALCITE)
            g.set(29, y, 33, CALCITE)
        elif y in all_ceils:
            g.set(27, y, 33, SMOOTH)
        elif y in all_plenums:
            g.set(27, y, 33, AIR)
            g.set(25, y, 33, AIR)
            g.set(29, y, 33, AIR)
            g.set(26, y, 32, AIR)
            g.set(27, y, 32, AIR)
            g.set(28, y, 32, AIR)
            if y in (3, 15, 26, 37, 48, 59, 70, 81, 92):
                g.set(27, y, 32, LANTERN_HANG)
        else:
            g.set(27, y, 33, AIR)
            g.set(25, y, 33, CYAN_GLASS)
            g.set(29, y, 33, CYAN_GLASS)
            g.set(26, y, 32, CYAN_GLASS)
            g.set(28, y, 32, CYAN_GLASS)
            g.set(27, y, 32, AIR)

    return g


def validate_tower(g: VoxelGrid) -> Dict[str, int]:
    """Valida vãos de 3 blocos, paredes ocas, corredor de 9 blocos no pátio e módulos BG2."""
    # 0. Corredor livre de 9 blocos entre a muralha interna (d=23) e o Keep (d=13)
    for y in range(1, 7):
        for coord in range(5, 14):  # d = 14..22 (9 blocos consecutivos livres!)
            assert g.get(coord, y, 20) == AIR, f"Corredor Oeste bloqueado em ({coord},{y},20)"
            assert g.get(54 - coord, y, 20) == AIR, f"Corredor Leste bloqueado em ({54-coord},{y},20)"
            assert g.get(20, y, coord) == AIR, f"Corredor Norte bloqueado em (20,{y},{coord})"
            assert g.get(20, y, 54 - coord) == AIR, f"Corredor Sul bloqueado em (20,{y},{54-coord})"

    # 1. Todos os 9 espaços técnicos de 3 blocos devem estar livres (AIR)
    plenum_ranges = [
        (1, 3), (13, 15), (24, 26),
        (35, 37), (46, 48), (57, 59),
        (68, 70), (79, 81), (90, 92),
    ]
    for y0, y1 in plenum_ranges:
        assert y1 - y0 + 1 == 3
        for px, pz in [(23, 23), (31, 23), (26, 32), (28, 32)]:
            for y in range(y0, y1 + 1):
                assert g.get(px, y, pz) == AIR, f"Plenum bloqueado em ({px},{y},{pz})={g.get(px,y,pz)}"

    # 2. Todos os 9 andares principais devem ter pé-direito >= 6
    floor_ranges = [
        (5, 11), (17, 22), (28, 33),
        (39, 44), (50, 55), (61, 66),
        (72, 77), (83, 88), (94, 99),
    ]
    for y0, y1 in floor_ranges:
        assert y1 - y0 + 1 >= 6
        for px, pz in [(23, 23), (31, 23)]:
            for y in range(y0, y1 + 1):
                assert g.get(px, y, pz) == AIR, f"Andar bloqueado em ({px},{y},{pz})={g.get(px,y,pz)}"

    # 3. Paredes externas ocas (duto de 1 bloco AIR dentro da parede de 3 blocos!)
    # Muralha externa (x=3 e x=51, z=22)
    for y in range(1, 11):
        assert g.get(3, y, 22) == AIR and g.get(51, y, 22) == AIR, f"Duto muralha bloqueado em y={y}"
    # Keep (x=15 e x=39, z=23 — pilar livre entre as janelas)
    for y in range(1, 24):
        assert g.get(15, y, 23) == AIR and g.get(39, y, 23) == AIR, f"Duto Keep bloqueado em y={y}"
    # Torre Média (x=16 e x=38, z=22)
    for y in range(27, 68):
        assert g.get(16, y, 22) == AIR and g.get(38, y, 22) == AIR, f"Duto Torre Média bloqueado em y={y}"
    # Torre Alta (x=17 e x=37, z=22)
    for y in range(71, 93):
        assert g.get(17, y, 22) == AIR and g.get(37, y, 22) == AIR, f"Duto Torre Alta bloqueado em y={y}"

    # 4. Garante que NENHUM bloco sólido vaza para fora dos bounding boxes dos 3 módulos BG2!
    counts: Counter[str] = Counter()
    for z in range(g.dz):
        for y in range(g.dy):
            for x in range(g.dx):
                st = g.get(x, y, z)
                bname = st[0]
                assert bname in ALLOWED_BLOCKS, f"Bloco inválido: {bname}"
                if bname == "minecraft:air":
                    continue
                counts[bname] += 1
                matched = False
                for mod in MODULES:
                    x0, x1, y0, y1, z0, z1 = mod["bounds"]  # type: ignore[misc]
                    if x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1:
                        matched = True
                        break
                assert matched, f"Bloco sólido ({bname}) em ({x},{y},{z}) fora dos limites dos 3 módulos BG2!"

    assert "minecraft:air" not in counts
    return dict(counts.most_common())


def export_bg2_slice(
    g: VoxelGrid,
    bounds: Tuple[int, int, int, int, int, int],
    name: str,
) -> Tuple[str, int, int]:
    """Serializa uma sub-região (x0..x1, y0..y1, z0..z1) no formato JSON do Building Gadgets 2."""
    x0, x1, y0, y1, z0, z1 = bounds
    mdx = x1 - x0 + 1
    mdy = y1 - y0 + 1
    mdz = z1 - z0 + 1
    vol = mdx * mdy * mdz
    assert vol < 100000, f"Módulo '{name}' excede limite de 100.000 blocos: {vol}"

    state_to_id: Dict[BlockState, int] = {AIR: 0}
    blockstatemap: List[BlockState] = [AIR]
    statelist: List[int] = []
    required: Counter[str] = Counter()

    # Ordem BG2 exata: z outer, y middle, x inner
    for z in range(z0, z1 + 1):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                st = g.get(x, y, z)
                if st not in state_to_id:
                    state_to_id[st] = len(blockstatemap)
                    blockstatemap.append(st)
                statelist.append(state_to_id[st])
                if st[0] != "minecraft:air":
                    required[st[0]] += 1

    assert len(statelist) == vol
    assert "minecraft:air" not in required

    def fmt_state(st: BlockState) -> str:
        bname, props = st
        if not props:
            return f'{{Name:"{bname}"}}'
        p_str = ",".join(f'{k}:"{v}"' for k, v in props)
        return f'{{Name:"{bname}",Properties:{{{p_str}}}}}'

    bsm_str = "[" + ",".join(fmt_state(s) for s in blockstatemap) + "]"
    sl_str = "[I;" + ",".join(str(i) for i in statelist) + "]"
    snbt = (
        f"{{blockstatemap:{bsm_str},"
        f"endpos:{{X:{mdx - 1},Y:{mdy - 1},Z:{mdz - 1}}},"
        f"startpos:{{X:0,Y:0,Z:0}},"
        f"statelist:{sl_str}}}"
    )

    payload = {
        "name": name,
        "statePosArrayList": snbt,
        "requiredItems": dict(sorted(required.items())),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False), vol, sum(required.values())


def build_html_preview(g: VoxelGrid, counts: Dict[str, int]) -> str:
    """Gera o visualizador HTML 3D interativo autocontido com câmera corrigida e corte de parede oca."""
    palette: List[str] = []
    name_to_idx: Dict[str, int] = {}
    voxels: List[List[int]] = []

    def shape_code(bname: str, props: Dict[str, str]) -> int:
        # 0: cube, 1: slab_bot, 2: slab_top, 3: wall/fence, 4: pane_x, 5: pane_z, 6: lantern, 7: ladder, 8: campfire, 9: banner
        if "slab" in bname or "trapdoor" in bname:
            return 2 if props.get("type") == "top" or props.get("half") == "top" else 1
        if "wall" in bname and "banner" not in bname:
            return 3
        if "fence" in bname:
            return 3
        if "pane" in bname or "iron_bars" in bname:
            return 5 if props.get("north") == "true" else 4
        if "lantern" in bname and "sea_lantern" not in bname:
            return 6
        if "ladder" in bname:
            return 7
        if "campfire" in bname:
            return 8
        if "banner" in bname:
            return 9
        return 0

    for y in range(g.dy):
        for z in range(g.dz):
            for x in range(g.dx):
                bname, props_tuple = g.get(x, y, z)
                if bname == "minecraft:air":
                    continue
                props = dict(props_tuple)
                if bname not in name_to_idx:
                    name_to_idx[bname] = len(palette)
                    palette.append(bname)
                voxels.append([x, y, z, name_to_idx[bname], shape_code(bname, props)])

    data_json = json.dumps(
        {
            "dx": g.dx,
            "dy": g.dy,
            "dz": g.dz,
            "palette": palette,
            "voxels": voxels,
            "counts": counts,
        },
        separators=(",", ":"),
    )

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Fortaleza-Torre do Sr. Urso v2 — FTB Evolution 2</title>
<style>
  :root {{
    --navy: #1A1240;
    --navy-panel: rgba(26, 18, 64, 0.92);
    --ext: #2C2170;
    --gold: #FFC24A;
    --gold-deep: #FF8A2E;
    --cream: #FFF3DE;
    --lilac: #E9DDFF;
    --cyan: #5CF2FF;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background: #100b29; color: var(--cream);
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    user-select: none;
  }}
  #canvas-wrap {{ position: fixed; inset: 0; }}
  canvas {{ display: block; width: 100%; height: 100%; cursor: grab; }}
  canvas:active {{ cursor: grabbing; }}

  .panel {{
    position: fixed; top: 12px; z-index: 20;
    background: var(--navy-panel);
    border: 2px solid var(--gold);
    clip-path: polygon(10px 0, calc(100% - 10px) 0, 100% 10px, 100% calc(100% - 10px), calc(100% - 10px) 100%, 10px 100%, 0 calc(100% - 10px), 0 10px);
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
    max-height: calc(100vh - 54px);
    display: flex; flex-direction: column;
    transition: transform 0.22s ease;
  }}
  #left-panel {{ left: 12px; width: 328px; }}
  #right-panel {{ right: 12px; width: 300px; }}
  .panel.collapsed {{ transform: translateY(calc(-100% + 44px)); }}

  .panel-header {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 9px 13px; background: rgba(44, 33, 112, 0.88);
    border-bottom: 1px solid rgba(255, 194, 74, 0.45);
    cursor: pointer;
  }}
  .brand-title {{
    font-weight: 800; font-size: 13px; letter-spacing: 0.5px;
    background: linear-gradient(180deg, #FFFFFF 0%, #FFE08A 45%, #FF8A2E 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    text-transform: uppercase;
  }}
  .brand-sub {{ font-size: 10px; color: var(--cyan); font-weight: 700; letter-spacing: 0.7px; }}
  .toggle-btn {{
    background: transparent; border: 1px solid var(--gold); color: var(--gold);
    font-size: 11px; font-weight: 700; padding: 2px 7px; cursor: pointer;
  }}
  .panel-body {{ padding: 10px 12px; overflow-y: auto; flex: 1; }}
  .panel-body::-webkit-scrollbar {{ width: 6px; }}
  .panel-body::-webkit-scrollbar-thumb {{ background: var(--ext); }}

  .sec-title {{
    font-size: 11px; font-weight: 800; text-transform: uppercase;
    letter-spacing: 0.7px; color: var(--gold);
    margin: 10px 0 6px; display: flex; justify-content: space-between; align-items: center;
  }}
  .sec-title:first-child {{ margin-top: 0; }}

  .btn-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 5px; }}
  .btn-grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; }}
  .btn {{
    background: rgba(44, 33, 112, 0.72); border: 1px solid rgba(255, 194, 74, 0.35);
    color: var(--cream); font-size: 11px; font-weight: 600;
    padding: 5px 7px; cursor: pointer; text-align: left;
    transition: background 0.15s, border-color 0.15s;
  }}
  .btn:hover {{ background: rgba(92, 242, 255, 0.16); border-color: var(--cyan); }}
  .btn.active {{ background: rgba(255, 194, 74, 0.25); border-color: var(--gold); color: #fff; }}
  .btn.center {{ text-align: center; }}

  .floor-list {{ display: flex; flex-direction: column; gap: 3px; }}
  .floor-btn {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 7px; font-size: 10.5px; cursor: pointer;
    background: rgba(44, 33, 112, 0.55); border: 1px solid rgba(255, 194, 74, 0.25);
    color: var(--cream);
  }}
  .floor-btn.plenum {{
    background: rgba(18, 52, 78, 0.65); border-color: rgba(92, 242, 255, 0.38);
    color: var(--cyan); font-weight: 700;
  }}
  .floor-btn.active {{ border-color: var(--gold); background: rgba(255, 194, 74, 0.24); color: #fff; }}
  .floor-tag {{ font-size: 9.5px; opacity: 0.85; }}

  .slider-row {{ margin: 6px 0; }}
  .slider-label {{ display: flex; justify-content: space-between; font-size: 11px; color: var(--lilac); margin-bottom: 2px; }}
  input[type=range] {{ width: 100%; accent-color: var(--gold); cursor: pointer; }}

  .stat-box {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }}
  .stat-item {{
    background: rgba(44, 33, 112, 0.55); border: 1px solid rgba(255, 194, 74, 0.28);
    padding: 5px 7px;
  }}
  .stat-val {{ font-size: 12.5px; font-weight: 800; color: var(--gold); }}
  .stat-lbl {{ font-size: 9.5px; color: var(--lilac); }}

  .mod-box {{
    display: flex; flex-direction: column; gap: 4px; margin-bottom: 8px;
  }}
  .mod-pill {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 5px 8px; font-size: 10.5px; cursor: pointer;
    background: rgba(16, 11, 41, 0.65); border: 1px solid rgba(92, 242, 255, 0.35);
    color: var(--cream);
  }}
  .mod-pill:hover {{ border-color: var(--gold); }}
  .mod-pill.active {{ border-color: var(--gold); background: rgba(255, 194, 74, 0.22); }}
  .mod-vol {{ color: var(--cyan); font-weight: 700; font-size: 10px; }}

  .mat-list {{ display: flex; flex-direction: column; gap: 3px; font-size: 11px; }}
  .mat-row {{
    display: flex; justify-content: space-between; gap: 8px;
    padding: 3px 6px; background: rgba(16, 11, 41, 0.55);
    border-left: 2px solid var(--gold);
  }}
  .mat-name {{ color: var(--cream); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .mat-qty {{ color: var(--cyan); font-weight: 700; white-space: nowrap; }}

  .badge-note {{
    margin-bottom: 8px; padding: 7px; font-size: 10.5px; line-height: 1.38;
    background: rgba(92, 242, 255, 0.1); border: 1px solid rgba(92, 242, 255, 0.4);
    color: var(--lilac);
  }}

  #hud-hint {{
    position: fixed; bottom: 10px; left: 50%; transform: translateX(-50%);
    z-index: 15; background: rgba(26, 18, 64, 0.88);
    border: 1px solid rgba(255, 194, 74, 0.45);
    padding: 5px 12px; font-size: 10.5px; color: var(--lilac);
    pointer-events: none; white-space: nowrap;
  }}

  @media (max-width: 960px) {{
    #left-panel {{ width: 230px; }}
    #right-panel {{ width: 220px; }}
    .btn-grid {{ grid-template-columns: 1fr; }}
    #hud-hint {{ display: none; }}
  }}
  @media (max-width: 720px) {{
    .panel {{ max-height: 44vh; }}
    #left-panel {{ width: 47vw; }}
    #right-panel {{ width: 47vw; }}
  }}
</style>
</head>
<body>
<div id="canvas-wrap"></div>

<div id="left-panel" class="panel">
  <div class="panel-header" onclick="togglePanel('left-panel')">
    <div>
      <div class="brand-sub">SR. URSO • FTB EVOLUTION 2 (v2)</div>
      <div class="brand-title">Fortaleza-Torre • 9 Andares</div>
    </div>
    <button class="toggle-btn" type="button">_</button>
  </div>
  <div class="panel-body">
    <div class="sec-title">Câmera & Inspeção</div>
    <div class="btn-grid">
      <button class="btn active" id="cam-hero" onclick="setCameraPreset('hero')">Visão Geral</button>
      <button class="btn" id="cam-facade" onclick="setCameraPreset('facade')">Fachada & Brasão</button>
      <button class="btn" id="cam-hollow" onclick="setCameraPreset('hollow')">Parede Oca (3 blocos)</button>
      <button class="btn" id="cam-cutaway" onclick="setCameraPreset('cutaway')">Corte: 9 Andares</button>
      <button class="btn" id="cam-crown" onclick="setCameraPreset('crown')">Coroa & Núcleo</button>
      <button class="btn" id="cam-spine" onclick="setCameraPreset('spine')">Coluna de Cabos</button>
    </div>
    <div class="btn-grid-3" style="margin-top:5px;">
      <button class="btn center active" id="light-day" onclick="setLighting('day')">Dia</button>
      <button class="btn center" id="light-sunset" onclick="setLighting('sunset')">Pôr do Sol</button>
      <button class="btn center" id="light-night" onclick="setLighting('night')">Noite</button>
    </div>

    <div class="sec-title">Cortes Manuais (X / Y)</div>
    <div class="slider-row">
      <div class="slider-label"><span>Altura Máx (Y)</span><span id="lbl-maxy">127</span></div>
      <input type="range" id="rng-maxy" min="0" max="127" value="127" oninput="onSliderChange()" />
    </div>
    <div class="slider-row">
      <div class="slider-label"><span>Altura Mín (Y)</span><span id="lbl-miny">0</span></div>
      <input type="range" id="rng-miny" min="0" max="127" value="0" oninput="onSliderChange()" />
    </div>
    <div class="slider-row">
      <div class="slider-label"><span>Corte Lateral (X)</span><span id="lbl-maxx">54</span></div>
      <input type="range" id="rng-maxx" min="0" max="54" value="54" oninput="onSliderChange()" />
    </div>

    <div class="sec-title">
      <span>9 Andares + Vãos Cabos (3h)</span>
      <button class="btn" style="padding:2px 6px;font-size:10px;" id="mode-btn" onclick="toggleSliceMode()">Modo: Isolar</button>
    </div>
    <div class="floor-list" id="floor-list"></div>
  </div>
</div>

<div id="right-panel" class="panel">
  <div class="panel-header" onclick="togglePanel('right-panel')">
    <div>
      <div class="brand-sub">BUILDING GADGETS 2 (3 PARTES)</div>
      <div class="brand-title">Ficha & Materiais</div>
    </div>
    <button class="toggle-btn" type="button">_</button>
  </div>
  <div class="panel-body">
    <div class="stat-box">
      <div class="stat-item"><div class="stat-val">55×128×55</div><div class="stat-lbl">Dimensões Totais</div></div>
      <div class="stat-item"><div class="stat-val">3 Partes &lt;82k</div><div class="stat-lbl">Compatível BG2</div></div>
      <div class="stat-item"><div class="stat-val" id="stat-blocks">0</div><div class="stat-lbl">Blocos Sólidos</div></div>
      <div class="stat-item"><div class="stat-val">9 + 9×(3h) + Pátio 9b</div><div class="stat-lbl">Andares + Vãos + Corredor</div></div>
    </div>

    <div class="sec-title">Módulos BG2 (Clique p/ Ver)</div>
    <div class="mod-box">
      <button class="mod-pill" id="mod-p1" onclick="selectModule('p1')"><span>Parte 1: Fortaleza (Pátio 9b)</span><span class="mod-vol">81.7k / 100k</span></button>
      <button class="mod-pill" id="mod-p2" onclick="selectModule('p2')"><span>Parte 2: Torre 3–6</span><span class="mod-vol">37.0k / 100k</span></button>
      <button class="mod-pill" id="mod-p3" onclick="selectModule('p3')"><span>Parte 3: 7–9 &amp; Coroa</span><span class="mod-vol">54.8k / 100k</span></button>
    </div>

    <div class="badge-note">
      <b>Pátio Amplo (9 blocos) + Paredes Ocas (3b):</b> como a base expandiu para 55×128×55, ela será entregue em <b>3 códigos BG2 encaixáveis</b> — todos abaixo do limite de 100k sem erros.
    </div>

    <div class="sec-title">Lista de Materiais (Survival)</div>
    <div class="mat-list" id="mat-list"></div>
  </div>
</div>

<div id="hud-hint">Arraste: Girar • Botão Direito / Shift+Arraste: Mover • Scroll: Zoom</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
if (typeof THREE === 'undefined') {{
  document.write('<script src="https://unpkg.com/three@0.128.0/build/three.min.js"><\\/script>');
}}
</script>
<script>
const TOWER_DATA = {data_json};

const FLOORS = [
  {{ id: 'all', label: 'Fortaleza-Torre Completa', tag: 'Y 0..127', minY: 0, maxY: 127, plenum: false }},
  {{ id: 'crown', label: 'Coroa Solar & Núcleo', tag: 'Y 101..127', minY: 101, maxY: 127, plenum: false }},
  {{ id: 'f9', label: 'Andar 9: Observatório & Espaço', tag: '6h | Y 93..100', minY: 93, maxY: 100, plenum: false }},
  {{ id: 'p8', label: '⚡ Espaço Cabos 8 (3 blocos)', tag: '3h | Y 90..92', minY: 90, maxY: 92, plenum: true }},
  {{ id: 'f8', label: 'Andar 8: Multiblocks & Endgame', tag: '6h | Y 82..89', minY: 82, maxY: 89, plenum: false }},
  {{ id: 'p7', label: '⚡ Espaço Cabos 7 (3 blocos)', tag: '3h | Y 79..81', minY: 79, maxY: 81, plenum: true }},
  {{ id: 'f7', label: 'Andar 7: Salão Arcano + Sacadas', tag: '6h | Y 71..78', minY: 71, maxY: 78, plenum: false }},
  {{ id: 'p6', label: '⚡ Espaço Cabos 6 (3 blocos)', tag: '3h | Y 68..70', minY: 68, maxY: 70, plenum: true }},
  {{ id: 'f6', label: 'Andar 6: Química & Fluidos', tag: '6h | Y 60..67', minY: 60, maxY: 67, plenum: false }},
  {{ id: 'p5', label: '⚡ Espaço Cabos 5 (3 blocos)', tag: '3h | Y 57..59', minY: 57, maxY: 59, plenum: true }},
  {{ id: 'f5', label: 'Andar 5: Fazendas & Abelhas', tag: '6h | Y 49..56', minY: 49, maxY: 56, plenum: false }},
  {{ id: 'p4', label: '⚡ Espaço Cabos 4 (3 blocos)', tag: '3h | Y 46..48', minY: 46, maxY: 48, plenum: true }},
  {{ id: 'f4', label: 'Andar 4: Automação & Processos', tag: '6h | Y 38..45', minY: 38, maxY: 45, plenum: false }},
  {{ id: 'p3', label: '⚡ Espaço Cabos 3 (3 blocos)', tag: '3h | Y 35..37', minY: 35, maxY: 37, plenum: true }},
  {{ id: 'f3', label: 'Andar 3: Energia & Reatores', tag: '6h | Y 27..34', minY: 27, maxY: 34, plenum: false }},
  {{ id: 'p2', label: '⚡ Espaço Cabos 2 (3 blocos)', tag: '3h | Y 24..26', minY: 24, maxY: 26, plenum: true }},
  {{ id: 'f2', label: 'Andar 2: Indústria + Brasão', tag: '6h | Y 16..23', minY: 16, maxY: 23, plenum: false }},
  {{ id: 'p1', label: '⚡ Espaço Cabos 1 (3 blocos)', tag: '3h | Y 13..15', minY: 13, maxY: 15, plenum: true }},
  {{ id: 'f1', label: 'Andar 1: Hall AE2 + Muralha', tag: '7h | Y 4..12', minY: 4, maxY: 12, plenum: false }},
  {{ id: 'p0', label: '⚡ Porão Cabos 0 (3 blocos)', tag: '3h | Y 0..3', minY: 0, maxY: 3, plenum: true }},
];

let sliceIsolate = true;
let activeFloorId = 'all';

function togglePanel(id) {{
  document.getElementById(id).classList.toggle('collapsed');
}}

function makePixelTexture(kind) {{
  const c = document.createElement('canvas');
  c.width = 16; c.height = 16;
  const ctx = c.getContext('2d');

  function fillNoise(baseRGB, amp) {{
    for (let y = 0; y < 16; y++) {{
      for (let x = 0; x < 16; x++) {{
        const n = (((x * 37 + y * 91) ^ (x * y * 13)) % (amp * 2 + 1)) - amp;
        const r = Math.max(0, Math.min(255, baseRGB[0] + n));
        const g = Math.max(0, Math.min(255, baseRGB[1] + n));
        const b = Math.max(0, Math.min(255, baseRGB[2] + n));
        ctx.fillStyle = `rgb(${{r}},${{g}},${{b}})`;
        ctx.fillRect(x, y, 1, 1);
      }}
    }}
  }}

  if (kind.includes('mossy_stone')) {{
    fillNoise([126, 134, 128], 11);
    ctx.fillStyle = '#4f7c3c';
    ctx.fillRect(2, 2, 4, 3); ctx.fillRect(9, 8, 5, 4); ctx.fillRect(3, 11, 4, 3);
    ctx.fillStyle = 'rgba(62,65,70,0.6)';
    for (let y of [0, 8]) ctx.fillRect(0, y, 16, 1);
  }} else if (kind.includes('stone_bricks') || kind.includes('stone_brick')) {{
    fillNoise([134, 138, 146], 10);
    ctx.fillStyle = 'rgba(65,68,75,0.65)';
    for (let y of [0, 8]) ctx.fillRect(0, y, 16, 1);
    ctx.fillRect(7, 0, 1, 8); ctx.fillRect(15, 8, 1, 8);
    if (kind.includes('chiseled')) {{
      ctx.strokeStyle = '#555b66'; ctx.lineWidth = 1;
      ctx.strokeRect(2.5, 2.5, 11, 11); ctx.strokeRect(5.5, 5.5, 5, 5);
    }}
  }} else if (kind.includes('polished_andesite')) {{
    fillNoise([145, 150, 156], 9);
    ctx.strokeStyle = 'rgba(90,94,102,0.5)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('andesite')) {{
    fillNoise([136, 140, 142], 14);
  }} else if (kind.includes('calcite')) {{
    fillNoise([218, 214, 206], 9);
    ctx.strokeStyle = 'rgba(170,165,156,0.55)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('smooth_stone')) {{
    fillNoise([164, 166, 170], 6);
    ctx.strokeStyle = 'rgba(110,114,120,0.45)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('deepslate')) {{
    fillNoise([62, 65, 84], 9);
    ctx.fillStyle = 'rgba(32,35,52,0.65)';
    ctx.fillRect(0, 7, 16, 1); ctx.fillRect(0, 15, 16, 1);
    ctx.fillRect(8, 0, 1, 8); ctx.fillRect(0, 8, 1, 8);
  }} else if (kind.includes('dark_prismarine')) {{
    fillNoise([48, 98, 102], 8);
    ctx.fillStyle = 'rgba(85,165,162,0.38)';
    ctx.fillRect(1, 1, 6, 6); ctx.fillRect(9, 9, 6, 6);
  }} else if (kind.includes('beehive') || kind.includes('honeycomb')) {{
    fillNoise([228, 156, 48], 10);
    ctx.fillStyle = 'rgba(166,88,16,0.68)';
    ctx.fillRect(2, 3, 12, 2); ctx.fillRect(2, 9, 12, 2);
  }} else if (kind.includes('barrel')) {{
    fillNoise([132, 92, 54], 9);
    ctx.fillStyle = '#474c54'; ctx.fillRect(0, 3, 16, 2); ctx.fillRect(0, 11, 16, 2);
  }} else if (kind.includes('hay_block')) {{
    fillNoise([214, 178, 54], 12);
    ctx.fillStyle = '#b84224'; ctx.fillRect(0, 4, 16, 2); ctx.fillRect(0, 11, 16, 2);
  }} else if (kind.includes('spruce') || kind.includes('ladder')) {{
    fillNoise([128, 86, 48], 9);
    ctx.fillStyle = 'rgba(72,44,22,0.55)';
    for (let y of [0, 4, 8, 12]) ctx.fillRect(0, y, 16, 1);
  }} else if (kind.includes('dark_oak')) {{
    fillNoise([66, 42, 24], 7);
    ctx.fillStyle = 'rgba(38,22,12,0.6)';
    for (let y of [0, 4, 8, 12]) ctx.fillRect(0, y, 16, 1);
  }} else if (kind.includes('gold_block')) {{
    fillNoise([252, 206, 68], 8);
    ctx.fillStyle = 'rgba(255,244,180,0.75)';
    ctx.fillRect(1, 1, 14, 2); ctx.fillRect(1, 1, 2, 14);
    ctx.fillStyle = 'rgba(190,122,20,0.65)';
    ctx.fillRect(1, 13, 14, 2); ctx.fillRect(13, 1, 2, 14);
  }} else if (kind.includes('sea_lantern')) {{
    fillNoise([154, 244, 250], 10);
    ctx.fillStyle = '#E8FFFF'; ctx.fillRect(3, 3, 10, 10);
  }} else if (kind.includes('shroomlight')) {{
    fillNoise([255, 198, 92], 12);
    ctx.fillStyle = '#FFF2C2'; ctx.fillRect(4, 4, 8, 8);
  }} else if (kind.includes('campfire')) {{
    ctx.fillStyle = '#5c3c20'; ctx.fillRect(0, 8, 16, 8);
    ctx.fillStyle = '#ff9824'; ctx.fillRect(3, 1, 10, 8);
    ctx.fillStyle = '#ffe470'; ctx.fillRect(5, 3, 6, 5);
  }} else if (kind.includes('iron_bars')) {{
    ctx.fillStyle = '#333842'; ctx.fillRect(0, 0, 16, 16);
    ctx.fillStyle = '#a8b0bc';
    for (let x of [2, 7, 12]) ctx.fillRect(x, 0, 2, 16);
  }} else if (kind.includes('yellow_wall_banner')) {{
    fillNoise([245, 205, 58], 8);
    ctx.fillStyle = '#ff8a2e'; ctx.fillRect(3, 3, 10, 10);
  }} else if (kind.includes('cyan_stained_glass')) {{
    ctx.fillStyle = '#4CE8FF'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#B8FAFF'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('orange_stained_glass')) {{
    ctx.fillStyle = '#FF962E'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#FFD38A'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('yellow_stained_glass')) {{
    ctx.fillStyle = '#FFE454'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#FFF9BF'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('lantern')) {{
    ctx.fillStyle = '#333642'; ctx.fillRect(0, 0, 16, 16);
    ctx.fillStyle = '#FFB84D'; ctx.fillRect(3, 4, 10, 8);
  }} else {{
    fillNoise([140, 140, 140], 8);
  }}

  const tex = new THREE.CanvasTexture(c);
  tex.magFilter = THREE.NearestFilter;
  tex.minFilter = THREE.NearestFilter;
  return tex;
}}

const wrap = document.getElementById('canvas-wrap');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x88b4e6);
scene.fog = new THREE.FogExp2(0x88b4e6, 0.0016);

const camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.5, 800);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
wrap.appendChild(renderer.domElement);

const hemiLight = new THREE.HemisphereLight(0xdff2ff, 0x453d68, 0.92);
scene.add(hemiLight);

const sunLight = new THREE.DirectionalLight(0xfff4dc, 0.92);
sunLight.position.set(70, 145, -75);
sunLight.castShadow = true;
sunLight.shadow.mapSize.set(2048, 2048);
sunLight.shadow.camera.near = 10;
sunLight.shadow.camera.far = 360;
const d = 80;
sunLight.shadow.camera.left = -d; sunLight.shadow.camera.right = d;
sunLight.shadow.camera.top = d; sunLight.shadow.camera.bottom = -d;
scene.add(sunLight);

const coreGlow = new THREE.PointLight(0xffb84d, 2.0, 64);
coreGlow.position.set(27, 114.5, 27);
scene.add(coreGlow);

const groundGeo = new THREE.PlaneGeometry(320, 320);
const groundMat = new THREE.MeshLambertMaterial({{ color: 0x417243 }});
const ground = new THREE.Mesh(groundGeo, groundMat);
ground.rotation.x = -Math.PI / 2;
ground.position.set(27, -0.51, 27);
ground.receiveShadow = true;
scene.add(ground);

const materials = TOWER_DATA.palette.map((name) => {{
  const tex = makePixelTexture(name);
  const isGlass = name.includes('glass');
  const isEmissive = name.includes('sea_lantern') || name.includes('shroomlight') || name.includes('lantern') || name.includes('campfire');
  const opts = {{ map: tex }};
  if (isGlass) {{
    opts.transparent = true;
    opts.opacity = 0.62;
    opts.depthWrite = false;
  }}
  if (isEmissive) {{
    opts.emissive = new THREE.Color(name.includes('sea_lantern') ? 0x55d8ea : 0xffaa33);
    opts.emissiveIntensity = 0.78;
  }}
  return new THREE.MeshLambertMaterial(opts);
}});

const groups = new Map();
for (const v of TOWER_DATA.voxels) {{
  const key = v[3] + '_' + v[4];
  if (!groups.has(key)) groups.set(key, []);
  groups.get(key).push(v);
}}

const boxGeo = new THREE.BoxGeometry(1, 1, 1);
const instancedGroups = [];
const dummy = new THREE.Object3D();

function applyVoxelTransform(obj, x, y, z, sh) {{
  obj.position.set(x, y, z);
  obj.scale.set(1, 1, 1);
  if (sh === 1) {{ obj.position.y = y - 0.25; obj.scale.set(1, 0.5, 1); }}
  else if (sh === 2) {{ obj.position.y = y + 0.25; obj.scale.set(1, 0.5, 1); }}
  else if (sh === 3) {{ obj.scale.set(0.45, 1, 0.45); }}
  else if (sh === 4) {{ obj.scale.set(1, 1, 0.22); }}
  else if (sh === 5) {{ obj.scale.set(0.22, 1, 1); }}
  else if (sh === 6) {{ obj.position.y = y - 0.15; obj.scale.set(0.42, 0.65, 0.42); }}
  else if (sh === 7) {{ obj.position.z = z + 0.42; obj.scale.set(0.82, 1, 0.12); }}
  else if (sh === 8) {{ obj.position.y = y - 0.15; obj.scale.set(0.85, 0.7, 0.85); }}
  else if (sh === 9) {{ obj.position.y = y - 0.25; obj.scale.set(0.75, 1.35, 0.12); }}
  obj.updateMatrix();
}}

for (const [key, list] of groups.entries()) {{
  const [bIdxStr, shStr] = key.split('_');
  const bIdx = parseInt(bIdxStr, 10);
  const sh = parseInt(shStr, 10);
  const mesh = new THREE.InstancedMesh(boxGeo, materials[bIdx], list.length);
  const bname = TOWER_DATA.palette[bIdx];
  const isGlass = bname.includes('glass');
  mesh.castShadow = !isGlass;
  mesh.receiveShadow = !isGlass;
  list.forEach((v, i) => {{
    applyVoxelTransform(dummy, v[0], v[1], v[2], sh);
    mesh.setMatrixAt(i, dummy.matrix);
  }});
  mesh.instanceMatrix.needsUpdate = true;
  scene.add(mesh);
  instancedGroups.push({{ mesh, list, sh }});
}}

function applyFilters() {{
  const minY = parseInt(document.getElementById('rng-miny').value, 10);
  const maxY = parseInt(document.getElementById('rng-maxy').value, 10);
  const maxX = parseInt(document.getElementById('rng-maxx').value, 10);
  document.getElementById('lbl-miny').textContent = minY;
  document.getElementById('lbl-maxy').textContent = maxY;
  document.getElementById('lbl-maxx').textContent = maxX;

  for (const grp of instancedGroups) {{
    let visibleCount = 0;
    for (const v of grp.list) {{
      if (v[0] <= maxX && v[1] >= minY && v[1] <= maxY) {{
        applyVoxelTransform(dummy, v[0], v[1], v[2], grp.sh);
        grp.mesh.setMatrixAt(visibleCount, dummy.matrix);
        visibleCount++;
      }}
    }}
    grp.mesh.count = visibleCount;
    grp.mesh.instanceMatrix.needsUpdate = true;
  }}
}}

function onSliderChange() {{
  const minEl = document.getElementById('rng-miny');
  const maxEl = document.getElementById('rng-maxy');
  if (parseInt(minEl.value, 10) > parseInt(maxEl.value, 10)) {{
    maxEl.value = minEl.value;
  }}
  applyFilters();
}}

// Ângulo inicial já aponta para a FRENTE-3/4 (mostrando Portão, Pátio 9b, Brasão e Coroa!)
const camState = {{
  target: new THREE.Vector3(27, 62, 27),
  goalTarget: new THREE.Vector3(27, 62, 27),
  theta: Math.PI - 0.52,
  goalTheta: Math.PI - 0.52,
  phi: 1.22,
  goalPhi: 1.22,
  radius: 206,
  goalRadius: 206,
}};

function shortestAngleGoal(current, desired) {{
  let diff = (desired - current) % (Math.PI * 2);
  if (diff > Math.PI) diff -= Math.PI * 2;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return current + diff;
}}

function setPresetActive(btnId) {{
  document.querySelectorAll('[id^="cam-"], [id^="mod-"], .floor-btn').forEach(b => b.classList.remove('active'));
  const el = document.getElementById(btnId);
  if (el) el.classList.add('active');
}}

function setCameraPreset(preset) {{
  setPresetActive('cam-' + preset);
  if (preset === 'hero') {{
    camState.goalTarget.set(27, 62, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.52);
    camState.goalPhi = 1.22; camState.goalRadius = 206;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 127;
    document.getElementById('rng-maxx').value = 54;
  }} else if (preset === 'facade') {{
    camState.goalTarget.set(27, 13, 12);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI);
    camState.goalPhi = 1.38; camState.goalRadius = 70;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 127;
    document.getElementById('rng-maxx').value = 54;
  }} else if (preset === 'hollow') {{
    // Corte horizontal mostrando a parede oca de 3 blocos + duto de cabos no interior da parede!
    camState.goalTarget.set(27, 41, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.48);
    camState.goalPhi = 0.36; camState.goalRadius = 58;
    document.getElementById('rng-miny').value = 38;
    document.getElementById('rng-maxy').value = 42;
    document.getElementById('rng-maxx').value = 54;
  }} else if (preset === 'cutaway') {{
    camState.goalTarget.set(27, 64, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, 1.50);
    camState.goalPhi = 1.32; camState.goalRadius = 208;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 127;
    document.getElementById('rng-maxx').value = 27;
  }} else if (preset === 'crown') {{
    camState.goalTarget.set(27, 113, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.45);
    camState.goalPhi = 1.30; camState.goalRadius = 50;
    document.getElementById('rng-miny').value = 92;
    document.getElementById('rng-maxy').value = 127;
    document.getElementById('rng-maxx').value = 54;
  }} else if (preset === 'spine') {{
    camState.goalTarget.set(27, 45, 33);
    camState.goalTheta = shortestAngleGoal(camState.theta, 1.25);
    camState.goalPhi = 1.28; camState.goalRadius = 46;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 100;
    document.getElementById('rng-maxx').value = 28;
  }}
  applyFilters();
}}

function selectModule(mid) {{
  setPresetActive('mod-' + mid);
  document.getElementById('rng-maxx').value = 54;
  if (mid === 'p1') {{
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 26;
    camState.goalTarget.set(27, 13, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.52);
    camState.goalPhi = 1.02; camState.goalRadius = 138;
  }} else if (mid === 'p2') {{
    document.getElementById('rng-miny').value = 27;
    document.getElementById('rng-maxy').value = 70;
    camState.goalTarget.set(27, 48, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.52);
    camState.goalPhi = 1.22; camState.goalRadius = 92;
  }} else {{
    document.getElementById('rng-miny').value = 71;
    document.getElementById('rng-maxy').value = 127;
    camState.goalTarget.set(27, 99, 27);
    camState.goalTheta = shortestAngleGoal(camState.theta, Math.PI - 0.52);
    camState.goalPhi = 1.22; camState.goalRadius = 98;
  }}
  applyFilters();
}}

function setLighting(mode) {{
  document.querySelectorAll('[id^="light-"]').forEach(b => b.classList.remove('active'));
  document.getElementById('light-' + mode).classList.add('active');
  if (mode === 'day') {{
    scene.background.setHex(0x88b4e6);
    scene.fog.color.setHex(0x88b4e6);
    hemiLight.color.setHex(0xdff2ff); hemiLight.groundColor.setHex(0x453d68); hemiLight.intensity = 0.92;
    sunLight.color.setHex(0xfff4dc); sunLight.intensity = 0.92;
    coreGlow.intensity = 2.0;
  }} else if (mode === 'sunset') {{
    scene.background.setHex(0x3c2159);
    scene.fog.color.setHex(0x3c2159);
    hemiLight.color.setHex(0xffb580); hemiLight.groundColor.setHex(0x271947); hemiLight.intensity = 0.80;
    sunLight.color.setHex(0xff8c42); sunLight.intensity = 1.08;
    coreGlow.intensity = 2.8;
  }} else {{
    scene.background.setHex(0x0c0922);
    scene.fog.color.setHex(0x0c0922);
    hemiLight.color.setHex(0x5567a8); hemiLight.groundColor.setHex(0x1d163c); hemiLight.intensity = 0.78;
    sunLight.color.setHex(0x89a5eb); sunLight.intensity = 0.52;
    coreGlow.intensity = 3.6;
  }}
}}

function toggleSliceMode() {{
  sliceIsolate = !sliceIsolate;
  document.getElementById('mode-btn').textContent = sliceIsolate ? 'Modo: Isolar' : 'Modo: Cortar Acima';
  selectFloor(activeFloorId);
}}

function selectFloor(fid) {{
  activeFloorId = fid;
  const f = FLOORS.find(item => item.id === fid) || FLOORS[0];
  document.querySelectorAll('.floor-btn').forEach(btn => {{
    btn.classList.toggle('active', btn.dataset.fid === fid);
  }});
  document.getElementById('rng-miny').value = sliceIsolate ? f.minY : 0;
  document.getElementById('rng-maxy').value = f.maxY;
  document.getElementById('rng-maxx').value = 54;
  camState.goalTarget.set(27, (f.minY + f.maxY) / 2, 27);
  camState.goalRadius = fid === 'all' ? 206 : (f.id === 'crown' ? 56 : 84);
  applyFilters();
}}

const floorListEl = document.getElementById('floor-list');
FLOORS.forEach(f => {{
  const b = document.createElement('button');
  b.className = 'floor-btn' + (f.plenum ? ' plenum' : '') + (f.id === 'all' ? ' active' : '');
  b.dataset.fid = f.id;
  b.innerHTML = `<span>${{f.label}}</span><span class="floor-tag">${{f.tag}}</span>`;
  b.onclick = () => selectFloor(f.id);
  floorListEl.appendChild(b);
}});

const matListEl = document.getElementById('mat-list');
let totalSolid = 0;
Object.entries(TOWER_DATA.counts).forEach(([name, qty]) => {{
  totalSolid += qty;
  const shortName = name.replace('minecraft:', '');
  const stacks = Math.floor(qty / 64);
  const rem = qty % 64;
  const stackStr = stacks > 0 ? `${{qty}} (${{stacks}}×64+${{rem}})` : `${{qty}}`;
  const row = document.createElement('div');
  row.className = 'mat-row';
  row.innerHTML = `<span class="mat-name" title="${{name}}">${{shortName}}</span><span class="mat-qty">${{stackStr}}</span>`;
  matListEl.appendChild(row);
}});
document.getElementById('stat-blocks').textContent = totalSolid.toLocaleString('pt-BR');

let dragMode = 0;
let prevX = 0, prevY = 0;
const cvs = renderer.domElement;
cvs.addEventListener('contextmenu', e => e.preventDefault());
cvs.addEventListener('mousedown', e => {{
  dragMode = (e.button === 2 || e.shiftKey) ? 2 : 1;
  prevX = e.clientX; prevY = e.clientY;
}});
window.addEventListener('mouseup', () => {{ dragMode = 0; }});
window.addEventListener('mousemove', e => {{
  if (!dragMode) return;
  const dx = e.clientX - prevX;
  const dy = e.clientY - prevY;
  prevX = e.clientX; prevY = e.clientY;
  if (dragMode === 1) {{
    camState.goalTheta -= dx * 0.008;
    camState.goalPhi = Math.max(0.12, Math.min(Math.PI * 0.49, camState.goalPhi - dy * 0.008));
  }} else {{
    const panSpeed = camState.goalRadius * 0.0014;
    const right = new THREE.Vector3(Math.cos(camState.theta), 0, -Math.sin(camState.theta));
    camState.goalTarget.addScaledVector(right, -dx * panSpeed);
    camState.goalTarget.y = Math.max(0, Math.min(127, camState.goalTarget.y + dy * panSpeed));
  }}
}});
cvs.addEventListener('wheel', e => {{
  e.preventDefault();
  camState.goalRadius = Math.max(16, Math.min(290, camState.goalRadius * (1 + e.deltaY * 0.001)));
}}, {{ passive: false }});

let touchMode = 0;
let prevTouchDist = 0;
cvs.addEventListener('touchstart', e => {{
  e.preventDefault();
  if (e.touches.length === 1) {{
    touchMode = 1;
    prevX = e.touches[0].clientX;
    prevY = e.touches[0].clientY;
  }} else if (e.touches.length === 2) {{
    touchMode = 2;
    prevTouchDist = Math.hypot(
      e.touches[0].clientX - e.touches[1].clientX,
      e.touches[0].clientY - e.touches[1].clientY
    );
  }}
}}, {{ passive: false }});
cvs.addEventListener('touchmove', e => {{
  e.preventDefault();
  if (touchMode === 1 && e.touches.length === 1) {{
    const dx = e.touches[0].clientX - prevX;
    const dy = e.touches[0].clientY - prevY;
    prevX = e.touches[0].clientX;
    prevY = e.touches[0].clientY;
    camState.goalTheta -= dx * 0.009;
    camState.goalPhi = Math.max(0.12, Math.min(Math.PI * 0.49, camState.goalPhi - dy * 0.009));
  }} else if (e.touches.length === 2) {{
    const dist = Math.hypot(
      e.touches[0].clientX - e.touches[1].clientX,
      e.touches[0].clientY - e.touches[1].clientY
    );
    if (prevTouchDist > 0 && dist > 0) {{
      camState.goalRadius = Math.max(16, Math.min(290, camState.goalRadius * (prevTouchDist / dist)));
    }}
    prevTouchDist = dist;
  }}
}}, {{ passive: false }});
cvs.addEventListener('touchend', e => {{
  if (e.touches.length === 0) touchMode = 0;
  else if (e.touches.length === 1) {{
    touchMode = 1;
    prevX = e.touches[0].clientX;
    prevY = e.touches[0].clientY;
  }}
}});

if (window.innerWidth <= 768) {{
  document.getElementById('left-panel').classList.add('collapsed');
  document.getElementById('right-panel').classList.add('collapsed');
}}

window.addEventListener('resize', () => {{
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}});

function animate() {{
  requestAnimationFrame(animate);
  const k = 0.24;
  camState.theta += (camState.goalTheta - camState.theta) * k;
  camState.phi += (camState.goalPhi - camState.phi) * k;
  camState.radius += (camState.goalRadius - camState.radius) * k;
  camState.target.lerp(camState.goalTarget, k);

  camera.position.x = camState.target.x + camState.radius * Math.sin(camState.phi) * Math.sin(camState.theta);
  camera.position.y = camState.target.y + camState.radius * Math.cos(camState.phi);
  camera.position.z = camState.target.z + camState.radius * Math.sin(camState.phi) * Math.cos(camState.theta);
  camera.lookAt(camState.target);
  renderer.render(scene, camera);
}}
animate();
</script>
</body>
</html>
"""
    return html


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerador da Fortaleza-Torre do Sr. Urso v2 (FTB Evolution 2)")
    parser.add_argument("--test-bg2", action="store_true", help="Valida estrutura e serialização dos 3 módulos BG2")
    parser.add_argument("--export-bg2", action="store_true", help="Salva os 3 arquivos JSON BG2 após aprovação")
    args = parser.parse_args()

    out_dir = Path(__file__).resolve().parent
    grid = build_tower()
    counts = validate_tower(grid)

    html_path = out_dir / "preview_torre_sr_urso.html"
    html_path.write_text(build_html_preview(grid, counts), encoding="utf-8")
    print(f"[OK] Preview HTML v2 gerado: {html_path}")
    print(f"[OK] Dimensões totais: {grid.dx}x{grid.dy}x{grid.dz} | Blocos sólidos: {sum(counts.values())} | Tipos: {len(counts)}")

    if args.test_bg2 or args.export_bg2:
        total_mod_items = 0
        for mod in MODULES:
            bg2_str, vol, mod_items = export_bg2_slice(
                grid,
                mod["bounds"],  # type: ignore[arg-type]
                str(mod["bg2_name"]),
            )
            parsed = json.loads(bg2_str)
            assert "statePosArrayList" in parsed and "requiredItems" in parsed
            total_mod_items += mod_items
            print(f"[OK] {mod['filename']}: volume={vol} (<100k) | solidos={mod_items} | json={len(bg2_str)} bytes")
            if args.export_bg2:
                mod_path = out_dir / str(mod["filename"])
                mod_path.write_text(bg2_str, encoding="utf-8")
                print(f"     -> Salvo em {mod_path}")
        assert total_mod_items == sum(counts.values()), (
            f"Soma dos módulos ({total_mod_items}) != total da torre ({sum(counts.values())})"
        )
        print(f"[OK] Soma exata dos 3 módulos verificada: {total_mod_items} blocos sólidos!")


if __name__ == "__main__":
    main()
