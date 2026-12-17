import pytest

from radar.food import food_drink


@pytest.mark.parametrize("text", [
    "Lunch will be provided on both days.",
    "Lunch and dinner provided",
    "Dinner is included for finalists.",
    "Free pizza for everyone who attends",
    "Complimentary breakfast on day two",
    "Meal vouchers for all participants",
    "Join us for lunch, sponsored by Acme",
    "1:00 - Lunch",
    "Registration 9am, lunch 1pm, demos 3pm",
    "Dinner and networking with the founders",
    "Breakfast at 8:30",
    "Free food for all participants",
    "Snacks will be served throughout.",
])
def test_food_only(text):
    assert food_drink(text) == "food"


@pytest.mark.parametrize("text", [
    "Tea 11:15 - Opening and keynote",
    "10:30 Tea & Coffee",
    "Free coffee for all",
    "Coke on us",
    "Chai and beverages at the venue",
    "Networking over drinks",
    "Soft drinks available",
    "Fresh juice counter",
])
def test_drinks_only(text):
    assert food_drink(text) == "drinks"


@pytest.mark.parametrize("text", [
    "Free food and drinks for all participants.",
    "Snacks and refreshments will be served.",
    "4:00 onwards - Tea, snacks and networking",
    "Lunch and coffee provided",
    "Food & beverages included",
    "Food, drinks and swag for every team",
    "Light refreshments",
    "Dinner and drinks with the founders",
])
def test_food_and_drinks(text):
    assert food_drink(text) == "both"


@pytest.mark.parametrize("text", [
    "Lunch break from 1 to 2 pm",
    "Dinner break at 8",
    "Coffee break at 4pm",
    "Tea break at 11",
    "Snack break and stretch",
    "Lunch time is 1 pm",
    "Lunch hour is free for exploring the campus",
    "Lunch session on resumes",
    "Coffee chat with the founders",
    "Visit the coffee shop next door",
    "Food security hackathon for NGOs",
    "Build a food delivery app",
    "FoodTech challenge",
    "No food provided at the venue",
    "No tea or coffee at the venue",
    "No lunch at the venue",
    "Bring your own lunch",
    "Food is not provided",
    "Dinner is not provided",
    "Food at your own cost",
    "",
])
def test_nothing(text):
    assert food_drink(text) == ""


def test_lunch_break_is_not_lunch_but_lunch_next_to_it_is():
    assert food_drink("Lunch break at 1 pm") == ""
    assert food_drink("Lunch break at 1 pm. Coffee break at 4.") == ""
    assert food_drink("1:00 - Lunch. 1:30 - Lunch break is over, back to demos") == "food"
    assert food_drink("Lunch break at 1 pm. Lunch is served at the cafeteria") == "food"


def test_perks_list_counts_a_bare_food_word():
    assert food_drink("", perks="Certificate / Swag / Food") == "food"
    assert food_drink("", perks="Lunch + goodies") == "food"
    assert food_drink("", perks="Swag / Tea") == "drinks"
    assert food_drink("", perks="Internship opportunity / Certificate") == ""
    assert food_drink("", perks="Lunch break") == ""


def test_kinds_combine_across_texts():
    assert food_drink("Build something in 24 hours.", "Round 1 online", "Free snacks at the finale") == "food"
    assert food_drink("Lunch served on day one.", "Free coffee all night") == "both"


def test_bringing_your_own_snack_is_not_food():
    assert food_drink("What to bring?\n- A small snack for yourself or to share, if you'd like.") == ""
