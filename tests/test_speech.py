from conch_phone.session import heard_so_far
from conch_phone.speech import for_voice, voice_name


def test_only_models_that_act_directions_out_receive_them():
    line = "[sighs] Go away. [laughs]"
    assert for_voice(line, "v4") == line
    assert for_voice(line, "v4_turbo") == line
    assert for_voice(line, "flash_v2_5") == "Go away."
    assert for_voice(line, "") == "Go away."


def test_the_model_is_part_of_the_voice_name():
    assert voice_name("abc", "v4") == "abc-v4"
    assert voice_name("abc", "") == "abc"


def test_directions_do_not_hide_what_the_caller_heard():
    sent = ["Go away.", "The key is gone."]
    assert heard_so_far(sent, "[sighs] The key") == "Go away. The key"
