# ELMFIRE - Eulerian Level set Model of FIRE Spread

ELMFIRE is an operational wildland fire spread model. Some of its common 
applications include:

* Forecasting spread of fires in real time
* Reconstructing spread of historical fires
* Quantifying landscape-scale potential fire behavior potential
* Estimating annual burn probability and fire severity

As part of the [Pyrecast project](https://pyrecast.org), ELMFIRE is used 
to forecast the spread of most large fires in the Continental US.

The mathematical formulation of ELMFIRE is presented in [its original 
journal article](https://doi.org/10.1016/j.firesaf.2013.08.014). For 
additional information, including instructions for how to get started 
using ELMFIRE, please visit [https://elmfire.io](https://elmfire.io/).

Questions? Contact [Chris Lautenberger](mailto:chris@cloudfire.ai).

## Python wildfire spread model (ELMFIRE-inspired)

This repository includes a lightweight Python wildfire spread model that
captures several ELMFIRE-like concepts (fuel-dependent ROS, wind/slope
directional spread, and finite burnout):

- Model engine: `cloudfire/wildfire_spread_model.py`
- CLI demo: `cloudfire/wildfire_spread_demo.py`
- Tests: `verification/python/test_wildfire_spread_model.py`

Run a demo:

```bash
python3 cloudfire/wildfire_spread_demo.py --width 80 --height 60 --steps 120 --print-every 30
```

Run tests:

```bash
python3 -m unittest verification/python/test_wildfire_spread_model.py
```
