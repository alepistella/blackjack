^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Changelog for package blackjack_base
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

0.9.0 (2026-11-30)
------------------
* Last version before the first stable one: the functions of BJ-SRM-001, verified by the automatic tests and on the stand. Version 1.0.0 follows the test on the floor
* A stop goes before every line that waits in the channel: the stop of the base, zero speed after a motion and the last zero of a stop are sent first and the waiting lines are dropped (BJ-ANM-001, ANM-012)
* Lifecycle state reads recover after a lost reply using a 2 s monotonic deadline; stale callbacks cannot replace a newer state (BJ-ANM-001, ANM-013)
* System tests on ROS 2 against the simulated base: gamepad, supervisor, faults of the link, whole launch, health check
* Tests of the machines and of the models run on Windows; the tests of the Linux devices are not collected there
* Coverage of the package measured in the test image at every run of the continuous integration

0.7.0 (2026-11-28)
------------------
* Gamepad machine and node ``gamepad``: arming, proportional command, stop button, release of the stop latch, disarming after 60 s without a command
* Lamp of the board as a machine of its own
* Authority over the commands in the driver: one commander at a time
* Gyroscope offset learned at rest; level reference of the accelerometer; service ``base_driver/set_level``
* Angular hard limit 5.8 rad/s

0.6.0 (2026-11-28)
------------------
* ROS 2 nodes on top of the machines: managed nodes ``base_driver`` and ``mcu``, supervisor, health check
* Stop latch that follows the sketch; hand-over of the link between the console and the ROS system

0.5.1 (2026-11-27)
------------------
* State machines of the link, of the UGV02 driver board and of the microcontroller; bench console
