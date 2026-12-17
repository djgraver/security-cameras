"""camwatch: a browser-based camera app with person/vehicle detection."""
import os

# PyTorch's OpenMP worker threads busy-wait between inferences by default, which shows up
# as several cores at 100% doing nothing. Make them sleep instead. Must be set before torch loads.
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
