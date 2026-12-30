# Spin Worlds

A spin bike ride for the Raspberry Pi 5. A reed switch on the flywheel moves you through 3D scenery while the screen calls tension, pedal speed, sprints and jumps.

## Put it on the Pi (once)

    git clone https://github.com/senorlloyd/spin-worlds ~/spin
    bash ~/spin/setup.sh

Then double-click **Spin Worlds** on the desktop. Alt+F4 closes it.

Reed switch: one wire to pin 11, the other to pin 25, with the Pi unplugged. Open **Bike setup** from the start screen to check the sensors and count your flywheel turns.

## Racing

Pick a course under **Race 19 riders**, or press **Race it** on any workout. The race starts when you pedal and ends at the finish line, so riding faster gets you there sooner. The other riders keep their own pace. They never slow down for you or chase you. Holding the middle of every target finishes near the front on easy and about 5th on medium. On hard you have to beat the targets to win.

## Get the newest version

    spin-update

Your bike settings (`config.json`) and your riders, rides and workouts (`data` folder) stay on the Pi. They are never uploaded. To back them up, copy the `data` folder to a USB stick.

## Try it on a Windows PC

Download the ZIP from the green Code button, unzip it and double-click `try-on-windows.bat`. A pretend rider pedals for you. Python must be installed. Practice rides are kept apart from real ones.

## Number pad

| Key | On the menus | While riding |
|---|---|---|
| 4 6 8 2 | move around | |
| Enter | select | |
| * | go back | choose a world |
| 0 | | pause or ride |
| 7 | | end the ride |
| + | | skip to the next cue (not in races) |
| / | | change the light |
| . | | hide or show stats |
| 5 | | sound on or off |
| 1 and 3 | | quieter, louder |

## How the numbers are worked out

- Pedal speed comes from the flywheel. Heart rate comes from the monitor.
- Speed and distance come from pedal speed, the hill, and the tension called on screen. The bike can't feel where the knob really is.
- Calories use heart rate, weight and age (Keytel and others, 2005) when it has all three and your heart rate is 90 or more. Otherwise they come from pedal speed and tension. Either way they are an estimate.
- Rides are saved every 20 seconds. Rides under a minute are not kept.

If something isn't working, look at `spin.log` in this folder.
