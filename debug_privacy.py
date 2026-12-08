
from audio_manager import AudioManager
am = AudioManager()
print(f"Privacy blocked: {am.is_privacy_blocked()}")
setup = am.get_best_audio_setup()
print(f"Primary mic ID: {setup['primary_mic']['id'] if setup['primary_mic'] else 'None'}")
for dev in setup['all_inputs']:
    print(f"Input: {dev['name']} -> {dev['id']}")
