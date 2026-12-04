import os

from launch import LaunchDescription
from launch.actions import GroupAction, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import PushRosNamespace
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():

    pkg_path = get_package_share_directory("gazebo_sim")

    navigation_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                pkg_path,
                "launch",
                "nav2",
                "navigation_launch.py"
            )
        ),
        launch_arguments={
            "namespace": "robot1",
            "use_sim_time": "true",
            "autostart": "true",
            "params_file": os.path.join(
                pkg_path,
                "config",
                "nav2_params.yaml"
            )
        }.items()
    )

    return LaunchDescription([
        GroupAction([
            PushRosNamespace("robot1"),
            navigation_launch
        ])
    ])
