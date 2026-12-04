# Unitree: merge teammate navigation + dialogue into existing startup package

This overlay is relative to the Git repository root (`~/go_sim/src`), not the colcon workspace. It assumes the `llm_navigation` package from the earlier startup patch is installed. The old `full_sim.launch.py` and all `gazebo_sim` files are unchanged. The three replacements are `llm_navigation/setup.py`, `llm_navigation/package.xml`, and `llm_navigation/llm_navigation/startup_check.py`. Review `git diff` for local changes after extracting.

## Install

```bash
cd ~/go_sim/src
git status
# Start from the branch containing the working startup package, with a clean tree.
git switch -c feature/llm-waypoint-control
unzip ~/unitree_llm_merge.zip -d ~/go_sim/src
git diff --stat
git diff -- llm_navigation
cd ~/go_sim
source /opt/ros/jazzy/setup.bash
source install/setup.bash
colcon build --symlink-install --packages-select llm_navigation
source install/setup.bash
```

If the build or launch reports missing ROS packages, install the matching Jazzy packages (`ros-jazzy-nav2-amcl`, `ros-jazzy-nav2-map-server`, `ros-jazzy-nav2-lifecycle-manager`).

## Saved-map simulation (one terminal)

Stop live SLAM and any separately started Nav2 first.

```bash
ros2 launch llm_navigation home_sim.launch.py
```

Uses the current `cafe.world`, robot launch, Nav2 launch and Nav2 parameters. Starts a root `/map_server` and `/robot1/amcl`, with namespaced TF and LiDAR and shared `/map`. Waits for map + TF before starting Nav2, then uses the existing walking readiness stage. Starts from an assumed initial pose (0,0,0), corresponding to the current robot spawn. **Verify actual robot pose and scan alignment in RViz**. If wrong, use 2D Pose Estimate or relaunch with `initial_x:=... initial_y:=... initial_yaw:=...` (meters, radians). Do not command destinations until localization is correct. A map/TF readiness gate does not prove localization accuracy. The original `go1sim` remains the live mapping mode; do not run both together.

## Named destination test (second terminal)

```bash
cd ~/go_sim
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run llm_navigation navigate --list
ros2 run llm_navigation navigate kitchen
```

Check RViz and Gazebo; test one destination at a time. Stop with Ctrl+C, which attempts to cancel the active goal. Verify the robot stops; if cancellation fails, stop the simulation. Do not issue other RViz/teleop goals at the same time. The client requires active map server, AMCL and Nav2 and rejects live SLAM. It does not prove map identity or collision-free reachability.

## LLM (same second terminal, after manual test)

The model is downloaded from Hugging Face on first use. Use the same Python version as ROS Jazzy (normally 3.12). The venv is outside the repo and exposes system ROS packages. Installing model dependencies does not modify the ROS system Python.

```bash
python3 -m venv --system-site-packages ~/.venvs/unitree-llm
source ~/.venvs/unitree-llm/bin/activate
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install transformers
python -c 'import rclpy, torch, transformers; print("imports OK")'
python -m llm_navigation.llm_node --dry-run
python -m llm_navigation.llm_node
```

Use `python -m` rather than the ROS entry point for the LLM so the venv interpreter is used. CPU inference may be slow or memory-heavy on a VM; first try dry-run. `quit` exits, ambiguous requests are clarified, invalid outputs are rejected. This version accepts one named destination at a time. It does not invent coordinates or publish motor commands.

## Tests

```bash
cd ~/go_sim/src/llm_navigation
python3 -m unittest discover -s tests
```

The map picker is optional: `python3 tools/map_pose_picker.py` (requires matplotlib). The map and ten destination coordinates were imported from teammate files. Existing Nav2 parameter tuning was deliberately preserved; the teammate's source and installed configs differed. All waypoint centers are free in the supplied map, but footprint clearance, AMCL convergence, actual map/world alignment, launch runtime and model inference are not verified here. Test in simulation before considering hardware use.

## Commit

```bash
cd ~/go_sim/src
git add llm_navigation LLM_MERGE_README.md
git diff --cached --stat
git status
git commit -m "Integrate saved-map localization and SmolLM2 waypoint navigation"
git push -u origin feature/llm-waypoint-control
```
