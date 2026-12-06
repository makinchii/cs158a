"""Colours and axis styling shared by every plot script.

Each algorithm keeps one colour in every figure. The three were checked for
colour-blind separation (worst pair delta-E 12.6 under deuteranopia).
"""
import matplotlib
matplotlib.use('Agg')          # write files; no display needed on the VM
import matplotlib.pyplot as plt

ALGOS = ['reno', 'cubic', 'bbr']
ALGO_COLOR = {'reno': '#257de0', 'cubic': '#f47230', 'bbr': '#00b894'}
ALGO_NAME = {'reno': 'Reno', 'cubic': 'CUBIC', 'bbr': 'BBR'}

INK = '#191919'        # titles, model curves
INK_2 = '#666666'      # tick labels, axis titles, annotations
GRID = '#e7e7e7'
AXIS = '#c2c2c2'

plt.rcParams.update({
    'font.size': 9, 'axes.titlesize': 10, 'axes.titleweight': 'bold',
    'axes.titlelocation': 'left', 'axes.edgecolor': AXIS,
    'axes.labelcolor': INK_2, 'xtick.color': INK_2, 'ytick.color': INK_2,
    'text.color': INK, 'axes.grid': True, 'grid.color': GRID,
    'grid.linewidth': 0.6, 'axes.spines.top': False,
    'axes.spines.right': False, 'legend.frameon': False,
    'savefig.dpi': 150, 'savefig.bbox': 'tight',
})
