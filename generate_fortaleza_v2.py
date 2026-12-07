#!/usr/bin/env python3
"""
Gerador da Fortaleza do Sr. Urso v2 ("Repaginada Fiel") — FTB Evolution 2 (MC 26.1.2 / NeoForge).

Parte diretamente do projeto original `base_claude_fortaleza.json` (Fortaleza do Sr. Urso, 48x131x48),
preservando 100% IDÊNTICOS a Cabeça do Urso 3D + Cartola + Faixa Vermelha + Monóculo Dourado (Y=111..130),
a placa "SR. URSO", as 4 torres de canto, o portão, o pátio aconchegante, os 10 andares e os 10 vãos de 3h,
enquanto aplica apenas os ajustes pedidos pelo Sr. Urso:
1. Paredes ocas de 3 blocos (camada externa + duto oco 1b AIR + camada interna) nas MURALHAS externas
   E em toda a TORRE central (com aberturas para os 10 vãos de cabos de 3h e portinholas de inspeção).
2. Variação rica de texturas nas paredes com Tijolo de Tufo (tuff_bricks, polished_tuff,
   chiseled_tuff_bricks, tuff_brick_stairs/slab/wall) misturada com stone_bricks, cracked/mossy e andesite.
3. Divisão em 3 módulos Building Gadgets 2 (cada um estritamente < 100.000 blocos).
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DX = 48
DY = 131
DZ = 48

BlockState = Tuple[str, Tuple[Tuple[str, str], ...]]

BEAR_BLOCK_NAMES = {
    "minecraft:brown_wool",
    "minecraft:smooth_sandstone",
    "minecraft:black_wool",
    "minecraft:red_wool",
    "minecraft:black_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:honeycomb_block",
}

ALLOWED_BLOCKS = {
    "minecraft:air",
    # Família Tufo (MC 1.21+ / 26.1.2)
    "minecraft:tuff",
    "minecraft:tuff_bricks",
    "minecraft:polished_tuff",
    "minecraft:chiseled_tuff_bricks",
    "minecraft:tuff_brick_stairs",
    "minecraft:tuff_brick_slab",
    "minecraft:tuff_brick_wall",
    # Pedra & Andesito
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:stone_bricks",
    "minecraft:mossy_stone_bricks",
    "minecraft:cracked_stone_bricks",
    "minecraft:chiseled_stone_bricks",
    "minecraft:stone_brick_stairs",
    "minecraft:stone_brick_slab",
    "minecraft:stone_brick_wall",
    "minecraft:cobblestone",
    "minecraft:smooth_stone",
    # Madeira & Aconchego
    "minecraft:stripped_spruce_log",
    "minecraft:spruce_planks",
    "minecraft:spruce_stairs",
    "minecraft:spruce_fence",
    "minecraft:spruce_door",
    "minecraft:spruce_trapdoor",
    "minecraft:dark_oak_planks",
    # Utilitários & Decoração
    "minecraft:glass_pane",
    "minecraft:iron_bars",
    "minecraft:ladder",
    "minecraft:lantern",
    "minecraft:glowstone",
    "minecraft:yellow_wall_banner",
    "minecraft:beehive",
    "minecraft:barrel",
    "minecraft:hay_block",
    "minecraft:campfire",
    # Escultura do Urso (preservada 100%)
    "minecraft:brown_wool",
    "minecraft:brown_terracotta",
    "minecraft:smooth_sandstone",
    "minecraft:black_wool",
    "minecraft:black_stained_glass",
    "minecraft:white_stained_glass",
    "minecraft:red_wool",
    "minecraft:honeycomb_block",
}

# 3 módulos Building Gadgets 2 (cada módulo estritamente < 100.000 blocos)
MODULES: List[Dict[str, object]] = [
    {
        "id": "p1",
        "filename": "v2_parte1_fortaleza_base.json",
        "title": "Parte 1: Muralha Oca, Portão, Pátio & Base (Y 0..24)",
        "bg2_name": "Fortaleza do Sr. Urso v2 — Parte 1 (Base & Muralha Oca)",
        "bounds": (0, 47, 0, 24, 0, 47),  # 48 x 25 x 48 = 57.600 (< 100k)
    },
    {
        "id": "p2",
        "filename": "v2_parte2_torre_media.json",
        "title": "Parte 2: Torre Média 3b Oca + Placa (Y 25..76)",
        "bg2_name": "Fortaleza do Sr. Urso v2 — Parte 2 (Torre Média)",
        "bounds": (11, 36, 25, 76, 11, 36),  # 26 x 52 x 26 = 35.152 (< 100k)
    },
    {
        "id": "p3",
        "filename": "v2_parte3_torre_urso_topo.json",
        "title": "Parte 3: Topo 8–10, Torreões & Cabeça do Urso (Y 77..130)",
        "bg2_name": "Fortaleza do Sr. Urso v2 — Parte 3 (Topo & Urso 3D)",
        "bounds": (11, 36, 77, 130, 11, 36),  # 26 x 54 x 26 = 36.504 (< 100k)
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


def parse_snbt_state(state_str: str) -> BlockState:
    m_name = re.search(r'Name:"([^"]+)"', state_str)
    if not m_name:
        raise ValueError(f"Estado inválido no SNBT: {state_str}")
    bname = m_name.group(1)
    props: Dict[str, str] = {}
    m_props = re.search(r"Properties:\{([^}]*)\}", state_str)
    if m_props:
        for k, v in re.findall(r'([a-zA-Z0-9_]+):"([^"]*)"', m_props.group(1)):
            props[k] = v
    return make_state(bname, **props)


def load_base_claude_grid(json_path: Path) -> VoxelGrid:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    snbt = data["statePosArrayList"]
    m_end = re.search(r"endpos:\{X:(\d+),Y:(\d+),Z:(\d+)\}", snbt)
    assert m_end, "endpos não encontrado"
    dx = int(m_end.group(1)) + 1
    dy = int(m_end.group(2)) + 1
    dz = int(m_end.group(3)) + 1
    assert (dx, dy, dz) == (DX, DY, DZ), f"Dimensões inesperadas: {dx}x{dy}x{dz}"

    m_bsm = re.search(r"blockstatemap:\[(.*?)\],endpos:", snbt)
    assert m_bsm, "blockstatemap não encontrado"
    bsm_raw = m_bsm.group(1)
    states: List[BlockState] = []
    depth = 0
    start: Optional[int] = None
    for i, ch in enumerate(bsm_raw):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                states.append(parse_snbt_state(bsm_raw[start : i + 1]))

    m_sl = re.search(r"statelist:\[I;([^\]]+)\]", snbt)
    assert m_sl, "statelist não encontrado"
    sl = [int(x) for x in m_sl.group(1).split(",")]
    assert len(sl) == dx * dy * dz

    g = VoxelGrid(dx, dy, dz)
    for z in range(dz):
        for y in range(dy):
            for x in range(dx):
                g.set(x, y, z, states[sl[x + dx * (y + dy * z)]])
    return g


def extract_bear_snapshot(base: VoxelGrid) -> Dict[Tuple[int, int, int], BlockState]:
    """Extrai todos os voxels da escultura da Cabeça do Urso + Cartola + Monóculo + Interior (Y=111..130)."""
    bear: Dict[Tuple[int, int, int], BlockState] = {}
    for y in range(111, 131):
        for z in range(15, 34):
            for x in range(15, 33):
                st = base.get(x, y, z)
                if st == AIR:
                    continue
                is_corner_turret_footprint = (x <= 15 or x >= 32) and (z <= 15 or z >= 32)
                if is_corner_turret_footprint and st[0] not in BEAR_BLOCK_NAMES:
                    continue
                if st[0] in BEAR_BLOCK_NAMES or (16 <= x <= 31 and 17 <= z <= 32):
                    bear[(x, y, z)] = st
    assert len(bear) > 1000, f"Snapshot do Urso pequeno demais: {len(bear)}"
    return bear


def apply_tuff_texture(st: BlockState, x: int, y: int, z: int) -> BlockState:
    """Enriquece alvenaria de pedra com Tijolo de Tufo e variações orgânicas, sem mexer em madeira/vidro/urso."""
    bname, props_tuple = st
    props = dict(props_tuple)
    h = (x * 19 + y * 37 + z * 53 + (x ^ z) * 11) % 32

    if bname in ("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:mossy_stone_bricks", "minecraft:andesite", "minecraft:cobblestone"):
        if h < 10:
            return make_state("minecraft:tuff_bricks")
        if h < 14:
            return make_state("minecraft:polished_tuff")
        if h == 14 and y % 5 == 0:
            return make_state("minecraft:chiseled_tuff_bricks")
        if h == 15 and y <= 4:
            return make_state("minecraft:tuff")
        if h < 18 and y <= 4:
            return make_state("minecraft:mossy_stone_bricks")
        if h < 21:
            return make_state("minecraft:cracked_stone_bricks")
        if h < 24:
            return make_state("minecraft:andesite")
        if h == 24:
            return make_state("minecraft:polished_andesite")
        return make_state("minecraft:stone_bricks")

    if bname == "minecraft:polished_andesite":
        if (x + z) % 2 == 0 or (y in (7, 11, 18, 22, 29, 33, 40, 44, 51, 55, 62, 66, 73, 77, 84, 88, 95, 99, 106, 110)):
            return make_state("minecraft:polished_tuff") if (x + y + z) % 3 != 0 else make_state("minecraft:tuff_bricks")
        return st

    if bname == "minecraft:chiseled_stone_bricks":
        return make_state("minecraft:chiseled_tuff_bricks")

    if bname == "minecraft:stone_brick_stairs":
        if (x + y + z) % 2 == 0 or y >= 6:
            return make_state("minecraft:tuff_brick_stairs", **props)
        return st

    if bname == "minecraft:stone_brick_slab":
        if (x + y + z) % 3 != 0:
            return make_state("minecraft:tuff_brick_slab", **props)
        return st

    if bname == "minecraft:stone_brick_wall":
        if (x + z) % 2 == 0:
            return make_state("minecraft:tuff_brick_wall", **props)
        return st

    return st


def build_fortaleza_v2(base_json_path: Optional[Path] = None) -> Tuple[VoxelGrid, Dict[Tuple[int, int, int], BlockState]]:
    if base_json_path is None:
        base_json_path = Path(__file__).resolve().parent / "base_claude_fortaleza.json"
    base = load_base_claude_grid(base_json_path)
    g = load_base_claude_grid(base_json_path)

    bear_snap = extract_bear_snapshot(base)

    STONE = make_state("minecraft:stone_bricks")
    TUFF_BRICKS = make_state("minecraft:tuff_bricks")
    POL_TUFF = make_state("minecraft:polished_tuff")
    CHISELED_TUFF = make_state("minecraft:chiseled_tuff_bricks")
    SPRUCE_LOG_Y = make_state("minecraft:stripped_spruce_log", axis="y")
    SPRUCE_PLANKS = make_state("minecraft:spruce_planks")
    TRAPDOOR_TOP = make_state("minecraft:spruce_trapdoor", facing="south", half="top", open="false", powered="false", waterlogged="false")
    PANE_EW = make_state("minecraft:glass_pane", east="true", north="false", south="false", waterlogged="false", west="true")
    PANE_NS = make_state("minecraft:glass_pane", east="false", north="true", south="true", waterlogged="false", west="false")

    # -------------------------------------------------------------------------
    # 1. SNAPSHOT DAS DECORAÇÕES EXTERNAS ORIGINAIS DA TORRE (anel 14/33, Y=7..109)
    # -------------------------------------------------------------------------
    ext_deco_z_neg: Dict[Tuple[int, int], BlockState] = {}  # z=14 -> vai para z=12
    ext_deco_z_pos: Dict[Tuple[int, int], BlockState] = {}  # z=33 -> vai para z=35 (inclui placa SR. URSO!)
    ext_deco_x_neg: Dict[Tuple[int, int], BlockState] = {}  # x=14 -> vai para x=12
    ext_deco_x_pos: Dict[Tuple[int, int], BlockState] = {}  # x=33 -> vai para x=35

    for y in range(7, 110):
        for c in range(14, 34):
            if base.get(c, y, 14) != AIR:
                ext_deco_z_neg[(c, y)] = base.get(c, y, 14)
            if base.get(c, y, 33) != AIR:
                ext_deco_z_pos[(c, y)] = base.get(c, y, 33)
            if base.get(14, y, c) != AIR:
                ext_deco_x_neg[(c, y)] = base.get(14, y, c)
            if base.get(33, y, c) != AIR:
                ext_deco_x_pos[(c, y)] = base.get(33, y, c)

    # Mapa exato de onde a parede interna 15/32 tinha janelas de vidro originalmente
    shaft_glass_ys = {13, 14, 15, 24, 25, 26, 35, 36, 37, 46, 47, 48, 57, 58, 59, 68, 69, 70, 79, 80, 81, 90, 91, 92, 101, 102, 103}
    plenum_ys = {8, 9, 10, 19, 20, 21, 30, 31, 32, 41, 42, 43, 52, 53, 54, 63, 64, 65, 74, 75, 76, 85, 86, 87, 96, 97, 98, 107, 108, 109}
    slab_rim_ys = {7, 11, 18, 22, 29, 33, 40, 44, 51, 55, 62, 66, 73, 77, 84, 88, 95, 99, 106}

    def has_window_at(face: str, coord: int, y: int) -> bool:
        if face == "N":
            return base.get(coord, y, 15)[0] == "minecraft:glass_pane"
        if face == "S":
            return base.get(coord, y, 32)[0] == "minecraft:glass_pane"
        if face == "W":
            return base.get(15, y, coord)[0] == "minecraft:glass_pane"
        return base.get(32, y, coord)[0] == "minecraft:glass_pane"

    # -------------------------------------------------------------------------
    # 2. MURALHA EXTERNA OCA DE 3 BLOCOS (substitui o miolo cobblestone z=3,44 / x=3,44 por AIR)
    # -------------------------------------------------------------------------
    # Norte (z=3, x=10..37) & Sul fora do portão (z=44, x=10..17 e 30..37)
    for y in range(1, 10):
        for x in range(10, 38):
            if g.get(x, y, 3)[0] != "minecraft:air":
                g.set(x, y, 3, AIR)
            if (x <= 17 or x >= 30) and g.get(x, y, 44)[0] != "minecraft:air":
                g.set(x, y, 44, AIR)
        # Oeste (x=3, z=10..37) & Leste (x=44, z=10..37)
        for z in range(10, 38):
            if g.get(3, y, z)[0] != "minecraft:air":
                g.set(3, y, z, AIR)
            if g.get(44, y, z)[0] != "minecraft:air":
                g.set(44, y, z, AIR)

    # Portinholas de inspeção (trapdoor) no topo da muralha Y=10 e acessos de cabo em Y=1..2
    for x in range(12, 36, 6):
        g.set(x, 10, 3, TRAPDOOR_TOP)
        if x <= 16 or x >= 31:
            g.set(x, 10, 44, TRAPDOOR_TOP)
        for ay in (1, 2):
            if g.get(x, ay, 4)[0] in ("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:mossy_stone_bricks", "minecraft:andesite"):
                g.set(x, ay, 4, AIR)
            if (x <= 16 or x >= 31) and g.get(x, ay, 43)[0] in ("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:mossy_stone_bricks", "minecraft:andesite"):
                g.set(x, ay, 43, AIR)
    for z in range(12, 36, 6):
        g.set(3, 10, z, TRAPDOOR_TOP)
        g.set(44, 10, z, TRAPDOOR_TOP)
        for ay in (1, 2):
            if z not in (22, 23, 24, 25):  # Evita colmeias encostadas na parede
                if g.get(4, ay, z)[0] in ("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:mossy_stone_bricks", "minecraft:andesite"):
                    g.set(4, ay, z, AIR)
                if g.get(43, ay, z)[0] in ("minecraft:stone_bricks", "minecraft:cracked_stone_bricks", "minecraft:mossy_stone_bricks", "minecraft:andesite"):
                    g.set(43, ay, z, AIR)

    # -------------------------------------------------------------------------
    # 3. BASE DA TORRE (Y=1..6) E CORPO DA TORRE (Y=7..109) COM PAREDE OCA 3 BLOCOS
    # -------------------------------------------------------------------------
    # Base (Y=1..6): oca o anel intermediário 14/33 preservando os 4 cantos e o portal Sul (x=21..26, z=32..34)
    for y in range(1, 7):
        for x in range(13, 35):
            for z in range(13, 35):
                ax = abs(x - 23.5)
                az = abs(z - 23.5)
                d = max(ax, az)
                if d == 9.5:  # anel 14 / 33
                    is_corner = ax >= 8.5 and az >= 8.5
                    is_south_door = (z >= 32 and 21 <= x <= 26)
                    if not is_corner and not is_south_door:
                        g.set(x, y, z, AIR)
                elif y == 6 and d == 10.5:  # anel 13 / 34 em Y=6 fecha a casca externa para receber a torre
                    if not (z == 34 and 22 <= x <= 25):
                        g.set(x, 6, z, TUFF_BRICKS)

    # Recolhe e limpa o antigo anel decorativo 14/33 (Y=7..109) e constrói parede 3b:
    #   15/32 (casca interna) | 14/33 (DUTO OCO AIR) | 13/34 (casca externa) + decorações deslocadas p/ 12/35!
    for y in range(7, 110):
        for x in range(13, 35):
            for z in range(13, 35):
                d = max(abs(x - 23.5), abs(z - 23.5))
                if d == 9.5:
                    # 14/33: cavidade oca contínua (cantos estruturais fechados para vedação!)
                    is_corner_post = (x in (14, 33)) and (z in (14, 33))
                    g.set(x, y, z, TUFF_BRICKS if is_corner_post else AIR)
                elif d == 10.5:
                    # 13/34: nova casca externa da torre replicando exatamente a modulação de andares/vãos!
                    is_outer_corner = (x in (13, 34)) and (z in (13, 34))
                    if y in slab_rim_ys:
                        g.set(x, y, z, POL_TUFF if (x + z) % 2 == 0 else TUFF_BRICKS)
                    elif y in plenum_ys:
                        if y in (8, 10, 19, 21, 30, 32, 41, 43, 52, 54, 63, 65, 74, 76, 85, 87, 96, 98, 107, 109):
                            axis = "x" if (z in (13, 34) and 14 <= x <= 33) else "z"
                            g.set(x, y, z, SPRUCE_LOG_Y if is_outer_corner else make_state("minecraft:stripped_spruce_log", axis=axis))
                        else:
                            g.set(x, y, z, TUFF_BRICKS if is_outer_corner else SPRUCE_PLANKS)
                    elif is_outer_corner:
                        g.set(x, y, z, SPRUCE_LOG_Y)
                    else:
                        g.set(x, y, z, STONE)

        # Aberturas de cabos na casca interna (15/32) nos vãos 3h para conectar parede oca -> piso técnico!
        if y in plenum_ys:
            for c in (18, 19, 28, 29):
                g.set(c, y, 15, AIR)
                g.set(c, y, 32, AIR)
                g.set(15, y, c, AIR)
                g.set(32, y, c, AIR)

    # Aplica vidros embutidos nas janelas da Torre através dos 3 blocos sem vazar a cavidade oca!
    for y in range(12, 106):
        if y not in shaft_glass_ys:
            continue
        # Norte (Z: 13 out, 14 vid, 15 in) & Sul (Z: 34 out, 33 vid, 32 in)
        for z_out, z_mid, z_in, pane, face in [(13, 14, 15, PANE_EW, "N"), (34, 33, 32, PANE_EW, "S")]:
            for wx in range(21, 27):
                # Coluna 22..25 é janela se tinha glass_pane em Claude; 21 e 26 vedam o duto lateralmente!
                if 22 <= wx <= 25 and has_window_at(face, wx, y):
                    g.set(wx, y, z_out, AIR)
                    g.set(wx, y, z_mid, pane)
                    g.set(wx, y, z_in, AIR)
                elif wx in (21, 26) and any(has_window_at(face, k, y) for k in range(22, 26)):
                    g.set(wx, y, z_mid, TUFF_BRICKS)
            # Peitoril e verga no duto (y-1 e y+1) para não vazar para cima/baixo na janela
            if any(has_window_at(face, k, y) for k in range(22, 26)):
                if (y - 1) not in shaft_glass_ys:
                    for wx in range(21, 27):
                        g.set(wx, y - 1, z_mid, TUFF_BRICKS)
                if (y + 1) not in shaft_glass_ys:
                    for wx in range(21, 27):
                        g.set(wx, y + 1, z_mid, TUFF_BRICKS)

        # Oeste (X: 13 out, 14 vid, 15 in) & Leste (X: 34 out, 33 vid, 32 in)
        for x_out, x_mid, x_in, pane, face in [(13, 14, 15, PANE_NS, "W"), (34, 33, 32, PANE_NS, "E")]:
            for wz in range(21, 27):
                if 22 <= wz <= 25 and has_window_at(face, wz, y):
                    g.set(x_out, y, wz, AIR)
                    g.set(x_mid, y, wz, pane)
                    g.set(x_in, y, wz, AIR)
                elif wz in (21, 26) and any(has_window_at(face, k, y) for k in range(22, 26)):
                    g.set(x_mid, y, wz, TUFF_BRICKS)
            if any(has_window_at(face, k, y) for k in range(22, 26)):
                if (y - 1) not in shaft_glass_ys:
                    for wz in range(21, 27):
                        g.set(x_mid, y - 1, wz, TUFF_BRICKS)
                if (y + 1) not in shaft_glass_ys:
                    for wz in range(21, 27):
                        g.set(x_mid, y + 1, wz, TUFF_BRICKS)

    # Recoloca TODAS as decorações externas originais de 14/33 deslocadas 2 blocos para fora (12/35),
    # preservando 100% a placa "SR. URSO" em honeycomb_block & dark_oak_planks + pilastras spruce!
    for (cx, cy), st in ext_deco_z_neg.items():
        g.set(cx, cy, 12, st)
    for (cx, cy), st in ext_deco_z_pos.items():
        # Lanternas originais (14,28,33) e (33,28,33) vão para (14,28,35) e (33,28,35) junto com toda a placa SR. URSO!
        g.set(cx, cy, 35, st)
    for (cz, cy), st in ext_deco_x_neg.items():
        if cz in (14, 33) and st[0] == "minecraft:lantern":
            continue
        g.set(12, cy, cz, st)
    for (cz, cy), st in ext_deco_x_pos.items():
        if cz in (14, 33) and st[0] == "minecraft:lantern":
            continue
        g.set(35, cy, cz, st)

    # -------------------------------------------------------------------------
    # 4. TOPO / CORBEL / PARAPEITO & 4 TORREÕES (deslocados +2 para fora p/ 11..36)
    #    E RESTAURAÇÃO BIT-A-BIT DA CABEÇA DO URSO ORIGINAL (Y=111..130)!
    # -------------------------------------------------------------------------
    # Limpa Y=108..119 em volta para reconstruir o parapeito + 4 torreões expandidos em 11..36 sem colisão
    for y in range(108, 120):
        for x in range(11, 37):
            for z in range(11, 37):
                # Em Y=108..109 preserva o interior 15..32 (parede oca 14/33 já está ok) e o vão de escada
                if y <= 109 and 13 <= x <= 34 and 13 <= z <= 34:
                    continue
                if y == 110 and 13 <= x <= 34 and 13 <= z <= 34:
                    continue
                g.set(x, y, z, AIR)

    # Y=108: anel corbel em 12/35 (espelhando 14/33 original com tuff_brick_stairs)
    for c in range(12, 36):
        if c in (12, 35):
            for x in (12, 35):
                for z in (12, 35):
                    g.set(x, 108, z, TUFF_BRICKS)
        else:
            g.set(c, 108, 12, make_state("minecraft:tuff_brick_stairs", facing="south", half="top", shape="straight", waterlogged="false"))
            g.set(c, 108, 35, make_state("minecraft:tuff_brick_stairs", facing="north", half="top", shape="straight", waterlogged="false"))
            g.set(12, 108, c, make_state("minecraft:tuff_brick_stairs", facing="east", half="top", shape="straight", waterlogged="false"))
            g.set(35, 108, c, make_state("minecraft:tuff_brick_stairs", facing="west", half="top", shape="straight", waterlogged="false"))

    # Y=109: anel corbel em 11/36 + remate 12/35 em pol_tuff / tuff_bricks
    for x in range(11, 37):
        for z in range(11, 37):
            d = max(abs(x - 23.5), abs(z - 23.5))
            if d == 12.5:  # 11 / 36
                if x in (11, 36) and z in (11, 36):
                    g.set(x, 109, z, POL_TUFF)
                elif z == 11:
                    g.set(x, 109, z, make_state("minecraft:tuff_brick_stairs", facing="south", half="top", shape="straight", waterlogged="false"))
                elif z == 36:
                    g.set(x, 109, z, make_state("minecraft:tuff_brick_stairs", facing="north", half="top", shape="straight", waterlogged="false"))
                elif x == 11:
                    g.set(x, 109, z, make_state("minecraft:tuff_brick_stairs", facing="east", half="top", shape="straight", waterlogged="false"))
                else:
                    g.set(x, 109, z, make_state("minecraft:tuff_brick_stairs", facing="west", half="top", shape="straight", waterlogged="false"))
            elif d == 11.5:  # 12 / 35
                g.set(x, 109, z, POL_TUFF if (x + z) % 2 == 0 else TUFF_BRICKS)

    # Y=110: terraço expandido para 11..36 (mantendo abertura exata da escada em (23,110,16))
    for x in range(11, 37):
        for z in range(11, 37):
            if 13 <= x <= 34 and 13 <= z <= 34:
                continue  # Já preservado da base (inclui buraco da escada!)
            g.set(x, 110, z, POL_TUFF)

    # Y=111..113: parapeito ameiado no anel 11/36 com lanternas (espelhando 13/34 original)
    for x in range(11, 37):
        for z in range(11, 37):
            d = max(abs(x - 23.5), abs(z - 23.5))
            if d == 12.5:
                g.set(x, 111, z, STONE)
                if (x + z) % 2 == 0:
                    g.set(x, 112, z, STONE)
                if x in (19, 28) and z in (11, 36):
                    g.set(x, 113, z, make_state("minecraft:lantern", hanging="false", waterlogged="false"))
                if z in (19, 28) and x in (11, 36):
                    g.set(x, 113, z, make_state("minecraft:lantern", hanging="false", waterlogged="false"))

    # Y=111..118: 4 mini torreões de canto deslocados 2 blocos p/ fora (cantos 11..13 e 34..36),
    # mantendo o design original de Claude (tijolos + pilares spruce + telhado spruce_stairs + lanterna)!
    for ox_base, tx0 in [(13, 11), (32, 34)]:
        for oz_base, tz0 in [(13, 11), (32, 34)]:
            for y in range(111, 119):
                for dx_t in range(3):
                    for dz_t in range(3):
                        st = base.get(ox_base + dx_t, y, oz_base + dz_t)
                        if st != AIR:
                            g.set(tx0 + dx_t, y, tz0 + dz_t, st)

    # -------------------------------------------------------------------------
    # 5. VARIAÇÃO DE BLOCOS COM TIJOLO DE TUFO NAS PAREDES (EXCLUINDO O URSO!)
    # -------------------------------------------------------------------------
    for y in range(DY):
        for z in range(DZ):
            for x in range(DX):
                # Nunca alterar nenhum bloco da região da Cabeça do Urso (Y>=111, x=15..32, z=16..33)
                if (x, y, z) in bear_snap:
                    continue
                # Nunca alterar blocos utilitários de pátio ou escadas/portas
                st = g.get(x, y, z)
                if st == AIR:
                    continue
                # Mantém Y=0 piso e teto interno suave onde apropriado, mas texturiza todas as paredes/pilares/torreões/ameias
                if y == 0 and 16 <= x <= 31 and 16 <= z <= 31:
                    continue
                g.set(x, y, z, apply_tuff_texture(st, x, y, z))

    # -------------------------------------------------------------------------
    # 6. RE-ESTAMPAGEM GARANTIDA 100% EXACT DA CABEÇA DO URSO + CARTOLA + MONÓCULO
    # -------------------------------------------------------------------------
    for (bx, by, bz), st in bear_snap.items():
        g.set(bx, by, bz, st)

    return g, bear_snap


def validate_fortaleza_v2(
    g: VoxelGrid,
    bear_snap: Dict[Tuple[int, int, int], BlockState],
) -> Dict[str, int]:
    """Valida preservação 100% exata do Urso, paredes ocas 3b, vãos 3h, Tijolo de Tufo e 3 módulos BG2."""
    # 1. Garante que TODOS os blocos da Cabeça do Urso + Cartola + Monóculo são 100% idênticos ao JSON original
    for (bx, by, bz), orig_st in bear_snap.items():
        cur_st = g.get(bx, by, bz)
        assert cur_st == orig_st, f"Bloco do Urso alterado em ({bx},{by},{bz}): {cur_st} != {orig_st}"

    # 2. Muralhas externas ocas de 3 blocos (duto contínuo AIR em Y=1..9)
    for y in range(1, 10):
        for x in range(11, 37):
            assert g.get(x, y, 3) == AIR, f"Duto muralha Norte bloqueado em ({x},{y},3)"
            if x <= 17 or x >= 30:
                assert g.get(x, y, 44) == AIR, f"Duto muralha Sul bloqueado em ({x},{y},44)"
        for z in range(11, 37):
            assert g.get(3, y, z) == AIR, f"Duto muralha Oeste bloqueado em (3,{y},{z})"
            assert g.get(44, y, z) == AIR, f"Duto muralha Leste bloqueado em (44,{y},{z})"

    # 3. Paredes da torre central ocas de 3 blocos (Y=1..109 nas colunas livres 16..20 e 27..31)
    for y in range(1, 110):
        for cx in (17, 29):
            assert g.get(cx, y, 14) == AIR, f"Duto torre Norte bloqueado em ({cx},{y},14)={g.get(cx,y,14)}"
            assert g.get(cx, y, 33) == AIR, f"Duto torre Sul bloqueado em ({cx},{y},33)={g.get(cx,y,33)}"
        for cz in (17, 29):
            assert g.get(14, y, cz) == AIR, f"Duto torre Oeste bloqueado em (14,{y},{cz})={g.get(14,y,cz)}"
            assert g.get(33, y, cz) == AIR, f"Duto torre Leste bloqueado em (33,{y},{cz})={g.get(33,y,cz)}"

    # 4. Todos os 10 vãos de cabos de 3 blocos de altura livres (Y=8..10 .. Y=107..109)
    plenums = [(8, 10), (19, 21), (30, 32), (41, 43), (52, 54), (63, 65), (74, 76), (85, 87), (96, 98), (107, 109)]
    for y0, y1 in plenums:
        for y in range(y0, y1 + 1):
            assert g.get(20, y, 20) == AIR and g.get(27, y, 27) == AIR, f"Plenum 3h bloqueado em Y={y}"

    # 5. Garante limites dos 3 módulos BG2 e presença de Tufo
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
    assert counts.get("minecraft:tuff_bricks", 0) > 1000, "Tijolo de tufo deve aparecer em destaque"
    assert counts.get("minecraft:brown_wool", 0) > 400, "Cabeça do Urso intacta obrigatória"
    return dict(counts.most_common())


def export_bg2_slice(
    g: VoxelGrid,
    bounds: Tuple[int, int, int, int, int, int],
    name: str,
) -> Tuple[str, int, int]:
    """Serializa uma sub-região no formato JSON exato do Building Gadgets 2."""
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


def build_html_preview_v2(g: VoxelGrid, counts: Dict[str, int]) -> str:
    """Visualizador HTML 3D v2 orientado para a frente +Z (Portão, Placa SR. URSO e Cabeça do Urso + Cartola)."""
    palette: List[str] = []
    name_to_idx: Dict[str, int] = {}
    voxels: List[List[int]] = []

    def shape_code(bname: str, props: Dict[str, str]) -> int:
        # 0: cube, 1: slab_bot, 2: slab_top, 3: wall/fence, 4: pane_x, 5: pane_z, 6: lantern, 7: ladder, 8: campfire, 9: banner
        if "slab" in bname or "trapdoor" in bname:
            return 2 if props.get("type") == "top" or props.get("half") == "top" else 1
        if ("wall" in bname and "banner" not in bname) or "fence" in bname:
            return 3
        if "pane" in bname or "iron_bars" in bname:
            return 5 if props.get("north") == "true" else 4
        if "lantern" in bname:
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
<title>Fortaleza do Sr. Urso v2 (Urso + Cartola &amp; Paredes Ocas + Tufo)</title>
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
  #left-panel {{ left: 12px; width: 332px; }}
  #right-panel {{ right: 12px; width: 304px; }}
  .panel.collapsed {{ transform: translateY(calc(-100% + 44px)); }}

  .panel-header {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 9px 13px; background: rgba(44, 33, 112, 0.88);
    border-bottom: 1px solid rgba(255, 194, 74, 0.45);
    cursor: pointer;
  }}
  .brand-title {{
    font-weight: 800; font-size: 13px; letter-spacing: 0.4px;
    background: linear-gradient(180deg, #FFFFFF 0%, #FFE08A 45%, #FF8A2E 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    text-transform: uppercase;
  }}
  .brand-sub {{ font-size: 10px; color: var(--cyan); font-weight: 700; letter-spacing: 0.6px; }}
  .toggle-btn {{
    background: transparent; border: 1px solid var(--gold); color: var(--gold);
    font-size: 11px; font-weight: 700; padding: 2px 7px; cursor: pointer;
  }}
  .panel-body {{ padding: 10px 12px; overflow-y: auto; flex: 1; }}
  .panel-body::-webkit-scrollbar {{ width: 6px; }}
  .panel-body::-webkit-scrollbar-thumb {{ background: var(--ext); }}

  .ver-switch {{
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 8px; padding: 5px 8px;
    background: rgba(16, 11, 41, 0.7); border: 1px solid rgba(92, 242, 255, 0.42);
    font-size: 10.5px; color: var(--lilac);
  }}
  .ver-link {{
    color: var(--cyan); text-decoration: none; font-weight: 700;
    padding: 2px 6px; border: 1px solid rgba(92, 242, 255, 0.5);
  }}
  .ver-link:hover {{ background: rgba(92, 242, 255, 0.16); color: #fff; }}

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

  .mod-box {{ display: flex; flex-direction: column; gap: 4px; margin-bottom: 8px; }}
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
      <div class="brand-sub">SR. URSO • VERSÃO 2 • BASE ORIGINAL + TUFO</div>
      <div class="brand-title">Fortaleza + Urso &amp; Cartola</div>
    </div>
    <button class="toggle-btn" type="button">_</button>
  </div>
  <div class="panel-body">
    <div class="ver-switch">
      <span>v2 (Urso Exato + Tufo + 3b)</span>
      <a class="ver-link" href="./">← Ver v1 (Coroa Solar)</a>
    </div>

    <div class="sec-title">Câmera & Inspeção</div>
    <div class="btn-grid">
      <button class="btn active" id="cam-hero" onclick="setCameraPreset('hero')">Visão Geral</button>
      <button class="btn" id="cam-bear" onclick="setCameraPreset('bear')">Urso &amp; Cartola</button>
      <button class="btn" id="cam-facade" onclick="setCameraPreset('facade')">Fachada &amp; Placa</button>
      <button class="btn" id="cam-hollow" onclick="setCameraPreset('hollow')">Torre Oca (3b)</button>
      <button class="btn" id="cam-wallhollow" onclick="setCameraPreset('wallhollow')">Muralha Oca (3b)</button>
      <button class="btn" id="cam-cutaway" onclick="setCameraPreset('cutaway')">Corte: 10 Andares</button>
    </div>
    <div class="btn-grid-3" style="margin-top:5px;">
      <button class="btn center active" id="light-day" onclick="setLighting('day')">Dia</button>
      <button class="btn center" id="light-sunset" onclick="setLighting('sunset')">Pôr do Sol</button>
      <button class="btn center" id="light-night" onclick="setLighting('night')">Noite</button>
    </div>

    <div class="sec-title">Cortes Manuais (X / Y)</div>
    <div class="slider-row">
      <div class="slider-label"><span>Altura Máx (Y)</span><span id="lbl-maxy">130</span></div>
      <input type="range" id="rng-maxy" min="0" max="130" value="130" oninput="onSliderChange()" />
    </div>
    <div class="slider-row">
      <div class="slider-label"><span>Altura Mín (Y)</span><span id="lbl-miny">0</span></div>
      <input type="range" id="rng-miny" min="0" max="130" value="0" oninput="onSliderChange()" />
    </div>
    <div class="slider-row">
      <div class="slider-label"><span>Corte Lateral (X)</span><span id="lbl-maxx">47</span></div>
      <input type="range" id="rng-maxx" min="0" max="47" value="47" oninput="onSliderChange()" />
    </div>

    <div class="sec-title">
      <span>10 Andares + 10 Vãos (3h)</span>
      <button class="btn" style="padding:2px 6px;font-size:10px;" id="mode-btn" onclick="toggleSliceMode()">Modo: Isolar</button>
    </div>
    <div class="floor-list" id="floor-list"></div>
  </div>
</div>

<div id="right-panel" class="panel">
  <div class="panel-header" onclick="togglePanel('right-panel')">
    <div>
      <div class="brand-sub">BUILDING GADGETS 2 (3 PARTES)</div>
      <div class="brand-title">Ficha v2 & Materiais</div>
    </div>
    <button class="toggle-btn" type="button">_</button>
  </div>
  <div class="panel-body">
    <div class="stat-box">
      <div class="stat-item"><div class="stat-val">48×131×48</div><div class="stat-lbl">Dimensões Exatas</div></div>
      <div class="stat-item"><div class="stat-val">3 Partes &lt;58k</div><div class="stat-lbl">Compatível BG2</div></div>
      <div class="stat-item"><div class="stat-val" id="stat-blocks">0</div><div class="stat-lbl">Blocos Sólidos</div></div>
      <div class="stat-item"><div class="stat-val">10 + 10×(3h)</div><div class="stat-lbl">Andares + Vãos</div></div>
    </div>

    <div class="sec-title">Módulos BG2 (Clique p/ Ver)</div>
    <div class="mod-box">
      <button class="mod-pill" id="mod-p1" onclick="selectModule('p1')"><span>Parte 1: Base &amp; Muralha Oca</span><span class="mod-vol">57.6k / 100k</span></button>
      <button class="mod-pill" id="mod-p2" onclick="selectModule('p2')"><span>Parte 2: Torre Média 3b</span><span class="mod-vol">35.2k / 100k</span></button>
      <button class="mod-pill" id="mod-p3" onclick="selectModule('p3')"><span>Parte 3: Topo &amp; Urso Exato</span><span class="mod-vol">36.5k / 100k</span></button>
    </div>

    <div class="badge-note">
      <b>Estrutura original + ajustes pedidos:</b> Cabeça do Urso + Cartola + Monóculo + Placa <b>100% originais</b>, agora com <b>paredes ocas de 3 blocos</b> na muralha e torre + textura em <b>Tijolo de Tufo</b>!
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
  {{ id: 'all', label: 'Fortaleza Completa v2', tag: 'Y 0..130', minY: 0, maxY: 130, plenum: false }},
  {{ id: 'bear', label: '🐻 Cabeça do Urso & Cartola', tag: 'Y 110..130', minY: 110, maxY: 130, plenum: false }},
  {{ id: 'p10', label: '⚡ Espaço Cabos 10 (Topo 3h)', tag: '3h | Y 107..109', minY: 107, maxY: 109, plenum: true }},
  {{ id: 'f10', label: 'Andar 10 (Cobertura)', tag: '6h | Y 99..106', minY: 99, maxY: 106, plenum: false }},
  {{ id: 'p9', label: '⚡ Espaço Cabos 9 (3 blocos)', tag: '3h | Y 96..98', minY: 96, maxY: 98, plenum: true }},
  {{ id: 'f9', label: 'Andar 9', tag: '6h | Y 88..95', minY: 88, maxY: 95, plenum: false }},
  {{ id: 'p8', label: '⚡ Espaço Cabos 8 (3 blocos)', tag: '3h | Y 85..87', minY: 85, maxY: 87, plenum: true }},
  {{ id: 'f8', label: 'Andar 8', tag: '6h | Y 77..84', minY: 77, maxY: 84, plenum: false }},
  {{ id: 'p7', label: '⚡ Espaço Cabos 7 (3 blocos)', tag: '3h | Y 74..76', minY: 74, maxY: 76, plenum: true }},
  {{ id: 'f7', label: 'Andar 7', tag: '6h | Y 66..73', minY: 66, maxY: 73, plenum: false }},
  {{ id: 'p6', label: '⚡ Espaço Cabos 6 (3 blocos)', tag: '3h | Y 63..65', minY: 63, maxY: 65, plenum: true }},
  {{ id: 'f6', label: 'Andar 6', tag: '6h | Y 55..62', minY: 55, maxY: 62, plenum: false }},
  {{ id: 'p5', label: '⚡ Espaço Cabos 5 (3 blocos)', tag: '3h | Y 52..54', minY: 52, maxY: 54, plenum: true }},
  {{ id: 'f5', label: 'Andar 5', tag: '6h | Y 44..51', minY: 44, maxY: 51, plenum: false }},
  {{ id: 'p4', label: '⚡ Espaço Cabos 4 (3 blocos)', tag: '3h | Y 41..43', minY: 41, maxY: 43, plenum: true }},
  {{ id: 'f4', label: 'Andar 4', tag: '6h | Y 33..40', minY: 33, maxY: 40, plenum: false }},
  {{ id: 'p3', label: '⚡ Espaço Cabos 3 (3 blocos)', tag: '3h | Y 30..32', minY: 30, maxY: 32, plenum: true }},
  {{ id: 'f3', label: 'Andar 3 (+ Lanternas)', tag: '6h | Y 22..29', minY: 22, maxY: 29, plenum: false }},
  {{ id: 'p2', label: '⚡ Espaço Cabos 2 (3 blocos)', tag: '3h | Y 19..21', minY: 19, maxY: 21, plenum: true }},
  {{ id: 'f2', label: 'Andar 2 (+ Placa SR. URSO)', tag: '6h | Y 11..18', minY: 11, maxY: 18, plenum: false }},
  {{ id: 'p1', label: '⚡ Espaço Cabos 1 (3 blocos)', tag: '3h | Y 8..10', minY: 8, maxY: 10, plenum: true }},
  {{ id: 'f1', label: 'Andar 1: Térreo, Portão & Muralha', tag: '7h | Y 0..7', minY: 0, maxY: 7, plenum: false }},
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

  if (kind.includes('chiseled_tuff')) {{
    fillNoise([98, 102, 92], 9);
    ctx.strokeStyle = '#4f5349'; ctx.lineWidth = 1;
    ctx.strokeRect(1.5, 1.5, 13, 13);
    ctx.strokeRect(4.5, 4.5, 7, 7);
    ctx.fillStyle = '#c2c4b4'; ctx.fillRect(6, 6, 4, 4);
  }} else if (kind.includes('tuff_brick')) {{
    fillNoise([98, 102, 94], 10);
    ctx.fillStyle = 'rgba(52,55,48,0.72)';
    for (let y of [0, 8]) ctx.fillRect(0, y, 16, 1);
    ctx.fillRect(7, 0, 1, 8); ctx.fillRect(15, 8, 1, 8);
    ctx.fillStyle = 'rgba(138,142,130,0.35)';
    ctx.fillRect(1, 1, 6, 1); ctx.fillRect(8, 9, 7, 1);
  }} else if (kind.includes('polished_tuff')) {{
    fillNoise([104, 108, 100], 8);
    ctx.strokeStyle = 'rgba(58,62,54,0.6)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind === 'minecraft:tuff') {{
    fillNoise([94, 98, 90], 14);
  }} else if (kind.includes('mossy_stone')) {{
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
    if (kind.includes('cracked')) {{
      ctx.fillStyle = '#383b42';
      ctx.fillRect(3, 3, 2, 1); ctx.fillRect(5, 4, 1, 3); ctx.fillRect(6, 7, 3, 1);
      ctx.fillRect(10, 10, 2, 1); ctx.fillRect(11, 11, 1, 3);
    }} else if (kind.includes('chiseled')) {{
      ctx.strokeStyle = '#555b66'; ctx.lineWidth = 1;
      ctx.strokeRect(2.5, 2.5, 11, 11); ctx.strokeRect(5.5, 5.5, 5, 5);
    }}
  }} else if (kind.includes('cobblestone')) {{
    fillNoise([118, 120, 124], 15);
    ctx.fillStyle = 'rgba(58,60,64,0.5)';
    ctx.fillRect(0, 5, 16, 1); ctx.fillRect(0, 11, 16, 1);
    ctx.fillRect(6, 0, 1, 6); ctx.fillRect(11, 5, 1, 6); ctx.fillRect(4, 11, 1, 5);
  }} else if (kind.includes('polished_andesite')) {{
    fillNoise([145, 150, 156], 9);
    ctx.strokeStyle = 'rgba(90,94,102,0.5)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('andesite')) {{
    fillNoise([136, 140, 142], 14);
  }} else if (kind.includes('smooth_stone')) {{
    fillNoise([164, 166, 170], 6);
    ctx.strokeStyle = 'rgba(110,114,120,0.45)'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('brown_wool')) {{
    fillNoise([116, 74, 44], 9);
  }} else if (kind.includes('brown_terracotta')) {{
    fillNoise([84, 52, 36], 7);
  }} else if (kind.includes('smooth_sandstone')) {{
    fillNoise([224, 206, 158], 7);
    ctx.fillStyle = 'rgba(196,174,124,0.4)'; ctx.fillRect(0, 15, 16, 1);
  }} else if (kind.includes('black_wool')) {{
    fillNoise([24, 24, 30], 5);
  }} else if (kind.includes('black_stained_glass')) {{
    ctx.fillStyle = '#14151c'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#2c2f3d'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('white_stained_glass')) {{
    ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#dce8ff'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('red_wool')) {{
    fillNoise([182, 42, 40], 8);
  }} else if (kind.includes('glowstone')) {{
    fillNoise([245, 202, 98], 14);
    ctx.fillStyle = '#fff5bd'; ctx.fillRect(4, 4, 8, 8);
  }} else if (kind.includes('glass_pane')) {{
    ctx.fillStyle = '#a8d8f0'; ctx.fillRect(0, 0, 16, 16);
    ctx.strokeStyle = '#ffffff'; ctx.strokeRect(0.5, 0.5, 15, 15);
  }} else if (kind.includes('beehive') || kind.includes('honeycomb')) {{
    fillNoise([234, 174, 48], 10);
    ctx.fillStyle = 'rgba(176,102,14,0.68)';
    ctx.fillRect(2, 3, 12, 2); ctx.fillRect(2, 9, 12, 2);
  }} else if (kind.includes('barrel')) {{
    fillNoise([132, 92, 54], 9);
    ctx.fillStyle = '#474c54'; ctx.fillRect(0, 3, 16, 2); ctx.fillRect(0, 11, 16, 2);
  }} else if (kind.includes('hay_block')) {{
    fillNoise([214, 178, 54], 12);
    ctx.fillStyle = '#b84224'; ctx.fillRect(0, 4, 16, 2); ctx.fillRect(0, 11, 16, 2);
  }} else if (kind.includes('stripped_spruce')) {{
    fillNoise([114, 82, 46], 8);
    ctx.fillStyle = 'rgba(78,54,28,0.45)';
    for (let x of [3, 8, 13]) ctx.fillRect(x, 0, 1, 16);
  }} else if (kind.includes('spruce') || kind.includes('ladder')) {{
    fillNoise([128, 86, 48], 9);
    ctx.fillStyle = 'rgba(72,44,22,0.55)';
    for (let y of [0, 4, 8, 12]) ctx.fillRect(0, y, 16, 1);
  }} else if (kind.includes('dark_oak')) {{
    fillNoise([66, 42, 24], 7);
    ctx.fillStyle = 'rgba(38,22,12,0.6)';
    for (let y of [0, 4, 8, 12]) ctx.fillRect(0, y, 16, 1);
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
scene.fog = new THREE.FogExp2(0x88b4e6, 0.0015);

const camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.5, 800);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
wrap.appendChild(renderer.domElement);

const hemiLight = new THREE.HemisphereLight(0xdff2ff, 0x453d68, 0.94);
scene.add(hemiLight);

// Sol frontal (+Z) iluminando a fachada, placa SR. URSO e o rosto do Urso!
const sunLight = new THREE.DirectionalLight(0xfff4dc, 0.92);
sunLight.position.set(62, 150, 85);
sunLight.castShadow = true;
sunLight.shadow.mapSize.set(2048, 2048);
sunLight.shadow.camera.near = 10;
sunLight.shadow.camera.far = 360;
const d = 82;
sunLight.shadow.camera.left = -d; sunLight.shadow.camera.right = d;
sunLight.shadow.camera.top = d; sunLight.shadow.camera.bottom = -d;
scene.add(sunLight);

const bearGlow = new THREE.PointLight(0xffd27a, 1.35, 58);
bearGlow.position.set(24, 118, 37);
scene.add(bearGlow);

const groundGeo = new THREE.PlaneGeometry(320, 320);
const groundMat = new THREE.MeshLambertMaterial({{ color: 0x417243 }});
const ground = new THREE.Mesh(groundGeo, groundMat);
ground.rotation.x = -Math.PI / 2;
ground.position.set(23.5, -0.51, 23.5);
ground.receiveShadow = true;
scene.add(ground);

const materials = TOWER_DATA.palette.map((name) => {{
  const tex = makePixelTexture(name);
  const isGlass = name.includes('glass_pane');
  const isBearEyeGlass = name === 'minecraft:black_stained_glass' || name === 'minecraft:white_stained_glass';
  const isEmissive = name.includes('glowstone') || name.includes('lantern') || name.includes('campfire');
  const opts = {{ map: tex }};
  if (isGlass) {{
    opts.transparent = true;
    opts.opacity = 0.60;
    opts.depthWrite = false;
  }} else if (isBearEyeGlass) {{
    opts.transparent = true;
    opts.opacity = name.includes('black') ? 0.92 : 0.98;
    if (name.includes('white')) {{
      opts.emissive = new THREE.Color(0xfff6d8);
      opts.emissiveIntensity = 0.72;
    }}
  }}
  if (isEmissive) {{
    opts.emissive = new THREE.Color(name.includes('glowstone') ? 0xffd068 : 0xffaa33);
    opts.emissiveIntensity = name.includes('glowstone') ? 0.90 : 0.78;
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
  const isGlass = bname.includes('glass_pane');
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

// Ângulo inicial aponta para +Z FRENTE-3/4 mostrando Portão, Placa SR. URSO, Tufo e Cabeça do Urso + Cartola!
const camState = {{
  target: new THREE.Vector3(23.5, 64, 23.5),
  goalTarget: new THREE.Vector3(23.5, 64, 23.5),
  theta: 0.46,
  goalTheta: 0.46,
  phi: 1.22,
  goalPhi: 1.22,
  radius: 196,
  goalRadius: 196,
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
    camState.goalTarget.set(23.5, 64, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.46);
    camState.goalPhi = 1.22; camState.goalRadius = 196;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 130;
    document.getElementById('rng-maxx').value = 47;
  }} else if (preset === 'bear') {{
    camState.goalTarget.set(24.5, 118, 25);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.34);
    camState.goalPhi = 1.32; camState.goalRadius = 46;
    document.getElementById('rng-miny').value = 100;
    document.getElementById('rng-maxy').value = 130;
    document.getElementById('rng-maxx').value = 47;
  }} else if (preset === 'facade') {{
    camState.goalTarget.set(23.5, 18, 35);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.05);
    camState.goalPhi = 1.40; camState.goalRadius = 62;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 130;
    document.getElementById('rng-maxx').value = 47;
  }} else if (preset === 'hollow') {{
    camState.goalTarget.set(23.5, 36, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.48);
    camState.goalPhi = 0.48; camState.goalRadius = 48;
    document.getElementById('rng-miny').value = 34;
    document.getElementById('rng-maxy').value = 38;
    document.getElementById('rng-maxx').value = 47;
  }} else if (preset === 'wallhollow') {{
    camState.goalTarget.set(23.5, 4, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.52);
    camState.goalPhi = 0.54; camState.goalRadius = 86;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 6;
    document.getElementById('rng-maxx').value = 47;
  }} else if (preset === 'cutaway') {{
    camState.goalTarget.set(23.5, 64, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 1.52);
    camState.goalPhi = 1.32; camState.goalRadius = 196;
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 130;
    document.getElementById('rng-maxx').value = 23;
  }}
  applyFilters();
}}

function selectModule(mid) {{
  setPresetActive('mod-' + mid);
  document.getElementById('rng-maxx').value = 47;
  if (mid === 'p1') {{
    document.getElementById('rng-miny').value = 0;
    document.getElementById('rng-maxy').value = 24;
    camState.goalTarget.set(23.5, 12, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.46);
    camState.goalPhi = 1.02; camState.goalRadius = 128;
  }} else if (mid === 'p2') {{
    document.getElementById('rng-miny').value = 25;
    document.getElementById('rng-maxy').value = 76;
    camState.goalTarget.set(23.5, 50, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.46);
    camState.goalPhi = 1.22; camState.goalRadius = 96;
  }} else {{
    document.getElementById('rng-miny').value = 77;
    document.getElementById('rng-maxy').value = 130;
    camState.goalTarget.set(23.5, 104, 23.5);
    camState.goalTheta = shortestAngleGoal(camState.theta, 0.46);
    camState.goalPhi = 1.22; camState.goalRadius = 96;
  }}
  applyFilters();
}}

function setLighting(mode) {{
  document.querySelectorAll('[id^="light-"]').forEach(b => b.classList.remove('active'));
  document.getElementById('light-' + mode).classList.add('active');
  if (mode === 'day') {{
    scene.background.setHex(0x88b4e6);
    scene.fog.color.setHex(0x88b4e6);
    hemiLight.color.setHex(0xdff2ff); hemiLight.groundColor.setHex(0x453d68); hemiLight.intensity = 0.94;
    sunLight.color.setHex(0xfff4dc); sunLight.intensity = 0.92;
    bearGlow.intensity = 1.35;
  }} else if (mode === 'sunset') {{
    scene.background.setHex(0x3c2159);
    scene.fog.color.setHex(0x3c2159);
    hemiLight.color.setHex(0xffb580); hemiLight.groundColor.setHex(0x271947); hemiLight.intensity = 0.80;
    sunLight.color.setHex(0xff8c42); sunLight.intensity = 1.08;
    bearGlow.intensity = 2.2;
  }} else {{
    scene.background.setHex(0x0c0922);
    scene.fog.color.setHex(0x0c0922);
    hemiLight.color.setHex(0x5567a8); hemiLight.groundColor.setHex(0x1d163c); hemiLight.intensity = 0.78;
    sunLight.color.setHex(0x89a5eb); sunLight.intensity = 0.52;
    bearGlow.intensity = 3.0;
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
  document.getElementById('rng-maxx').value = 47;
  camState.goalTarget.set(23.5, (f.minY + f.maxY) / 2, 23.5);
  camState.goalRadius = fid === 'all' ? 196 : (f.id === 'bear' ? 50 : 76);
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
    camState.goalTarget.y = Math.max(0, Math.min(130, camState.goalTarget.y + dy * panSpeed));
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
    parser = argparse.ArgumentParser(description="Gerador da Fortaleza do Sr. Urso v2 (Base Claude + Tufo + Paredes Ocas 3b)")
    parser.add_argument("--test-bg2", action="store_true", help="Valida estrutura e serialização dos 3 módulos BG2")
    parser.add_argument("--export-bg2", action="store_true", help="Salva os 3 arquivos JSON BG2 após aprovação")
    args = parser.parse_args()

    out_dir = Path(__file__).resolve().parent
    grid, bear_snap = build_fortaleza_v2(out_dir / "base_claude_fortaleza.json")
    counts = validate_fortaleza_v2(grid, bear_snap)

    html_path = out_dir / "v2.html"
    html_path.write_text(build_html_preview_v2(grid, counts), encoding="utf-8")
    print(f"[OK] Preview HTML v2 gerado: {html_path}")
    print(f"[OK] Dimensões totais: {grid.dx}x{grid.dy}x{grid.dz} | Blocos sólidos: {sum(counts.values())} | Urso exato: {len(bear_snap)} blocos | Tipos: {len(counts)}")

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
        print(f"[OK] Soma exata dos 3 módulos v2 verificada: {total_mod_items} blocos sólidos!")


if __name__ == "__main__":
    main()
