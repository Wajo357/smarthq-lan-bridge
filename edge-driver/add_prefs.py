
import glob



pref_block = """

preferences:

  - name: piIpOverride

    title: Bridge IP Override (Optional)

    description: Leave blank for automatic discovery, or enter Pi IP (e.g. 192.168.1.50)

    required: false

    preferenceType: string

    definition:

      stringType: text

      default: ""

"""



for path in glob.glob("/home/pi/ge-edge-driver/profiles/*.yml"):

    with open(path, "r") as f:

        txt = f.read()

    if "piIpOverride" not in txt:

        with open(path, "w") as f:

            f.write(txt.rstrip() + "\n" + pref_block)

print("Added optional IP preference to all profiles!")

