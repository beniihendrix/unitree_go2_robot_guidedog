"""Select goal and heading from saved occupancy map; no hard-coded home path."""
import argparse
import math
from pathlib import Path
import yaml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('map', type=Path, nargs='?', default=Path(__file__).resolve().parents[1] / 'maps/cafe_world_map_v2.yaml')
    args = parser.parse_args()
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg
    config = yaml.safe_load(args.map.read_text())
    if config['origin'][2] != 0:
        raise ValueError('This picker assumes an axis-aligned map')
    ox, oy, _ = config['origin']
    resolution = config['resolution']
    img = mpimg.imread(args.map.parent / config['image'])
    height, width = img.shape[:2]
    plt.imshow(img, cmap='gray', origin='upper')
    plt.title('1st click = goal, 2nd click = heading')
    points = plt.ginput(2, timeout=-1)
    plt.close()
    if len(points) != 2:
        return
    (u1,v1),(u2,v2) = points
    if not (0 <= u1 < width and 0 <= v1 < height):
        raise ValueError('Goal outside map')
    x = ox+(u1+.5)*resolution
    y = oy+(height-v1-.5)*resolution
    yaw = math.atan2(v1-v2,u2-u1)
    print(yaml.safe_dump({'x':round(x,3),'y':round(y,3),'z':round(math.sin(yaw/2),6),'w':round(math.cos(yaw/2),6)},sort_keys=False))

if __name__ == '__main__':
    main()
