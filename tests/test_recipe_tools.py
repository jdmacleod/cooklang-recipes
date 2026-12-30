"""The checks a rewritten recipe passes. Every recipe and sentence here is invented."""

import unittest

from tools.compare_source import amounts, compare
from tools.fetch_source import marked_text, recipe_text
from tools.find_similar import Known, similar

SOURCE = """Harbour oat loaf
Ingredients
1 1/2 cups (180 g) oat flour
2 eggs
½ teaspoon salt
200 g sugar
Instructions
Preheat your oven to 350°F (175°C) and grease a small loaf tin with plenty of butter.
Whisk everything until the batter falls from the spoon in one thick ribbon.
Bake for 40 to 45 minutes.
"""

RECIPE = """---
title: Harbour oat loaf
source: Harbour Oat Loaf, Invented Kitchen, https://example.com/oat-loaf
---

Heat the oven to 350°F. Butter a #loaf pan{}.

Beat the @oat flour{180%g}, @eggs{2}, @salt{1/2%tsp} and @sugar{200%g} to a thick
batter.

Bake ~{40%minutes} to 45 minutes.
"""


def check(recipe: str = RECIPE, source: str = SOURCE) -> list[str]:
    return compare(recipe, source, source_is_cook=False)


class CompareSource(unittest.TestCase):
    def test_a_rewritten_recipe_passes(self):
        self.assertEqual(check(), [])

    def test_a_copied_sentence_fails(self):
        line = "Whisk everything until the batter falls from the spoon in one thick ribbon."
        (problem,) = check(RECIPE + "\n" + line + "\n")
        self.assertIn("until the batter falls from the spoon", problem)

    def test_a_copied_sentence_fails_through_its_markup(self):
        line = "Whisk everything until the @batter{} falls from the #spoon{} in one thick ribbon."
        self.assertIn("copied wording", check(RECIPE + "\n" + line + "\n")[0])

    def test_seven_words_in_common_are_allowed(self):
        self.assertEqual(check(RECIPE + "\nMix until the batter falls from the spoon.\n"), [])

    def test_a_changed_amount_fails_both_ways(self):
        problems = check(RECIPE.replace("{200%g}", "{300%g}"))
        self.assertIn("ingredient amount not in the source: 300 g", problems)
        self.assertIn("ingredient amount missing from the recipe: 200 g", problems)

    def test_a_deliberate_change_passes_when_it_is_said(self):
        changed = RECIPE.replace("{200%g}", "{300%g}")
        self.assertEqual(check(changed + "\n-- changed: 300 g sugar, not 200 g\n"), [])

    def test_a_dropped_ingredient_fails(self):
        problems = check(RECIPE.replace("@eggs{2}, ", ""))
        self.assertEqual(problems, ["ingredient amount missing from the recipe: 2"])

    def test_temperature_and_time_are_compared(self):
        problems = check(RECIPE.replace("350°F", "400°F").replace("{40%", "{20%"))
        self.assertIn("step amount not in the source: 400°F", problems)
        self.assertIn("step amount not in the source: 20 minutes", problems)

    def test_a_clipped_cook_file_is_a_source_too(self):
        clipped = "---\ntitle: X\n---\n\nHeat to 350°F. Mix @oat flour{180%g}, @eggs{2}, "
        clipped += "@salt{1/2%tsp}, @sugar{200%g}. Bake ~{40%minutes} to 45 minutes.\n"
        self.assertEqual(compare(RECIPE, clipped, source_is_cook=True), [])

    def test_the_lines_above_the_ingredients_are_not_the_recipe(self):
        self.assertEqual(check(source=SOURCE.replace("loaf\n", "loaf\nTime: 3 hours\n", 1)), [])

    def test_water_set_aside_in_passing_is_not_missing(self):
        source = SOURCE.replace("200 g sugar", "200 g sugar\n1 cup hot water, reserved")
        self.assertEqual(check(RECIPE + "\nKeep 1 cup of the water.\n", source), [])

    def test_a_source_with_no_ingredient_list_says_so(self):
        self.assertIn("no ingredient list", " ".join(check(source="Bake it for 40 minutes.")))

    def test_amounts_read_fractions_ranges_and_equal_units(self):
        self.assertTrue(amounts("1½ cups")[0].same(amounts("1 1/2 cup")[0]))
        self.assertTrue(amounts("1 lb")[0].same(amounts("454 g")[0]))
        self.assertFalse(amounts("1 tsp")[0].same(amounts("1 tbsp")[0]))
        self.assertEqual(len(amounts("40 to 45 minutes")), 2)

    def test_amounts_read_the_ways_pages_write_them(self):
        self.assertEqual(amounts("heat to 325 degrees")[0].dimension, "fahrenheit")
        self.assertTrue(amounts("350˚F")[0].same(amounts("350°F")[0]))
        self.assertEqual([a.dimension for a in amounts("one 24- to 25-oz. jar")], ["mass"] * 2)
        self.assertEqual(amounts("about ½ cup")[0].text, "1/2 cup")
        self.assertTrue(amounts("1 hour 20 minutes")[0].same(amounts("80 minutes")[0]))
        self.assertEqual(amounts("about 6 \xadminutes")[0].dimension, "time")
        self.assertTrue(amounts("2.5 fl_oz")[0].same(amounts("2½ oz")[0]))
        self.assertEqual(amounts("proof at 70-75 \u030aF")[1].dimension, "fahrenheit")
        both = amounts("⅔ cup (4⅔ ounces/132 grams)")
        self.assertEqual([a.text for a in both], ["2/3 cup", "4 2/3 ounces", "132 grams"])
        self.assertEqual([a.dimension for a in amounts("6 hours, or up to 8.")], ["time"] * 2)
        self.assertEqual(len([a for a in amounts("12 hours, or up to 1 month") if a.dimension == "time"]), 1)
        self.assertEqual(amounts("turn the apple 90 degrees"), [])
        self.assertFalse(amounts("2 fl_oz")[0].same(amounts("2½ oz")[0]))
        self.assertFalse(amounts("8 fl_oz")[0].same(amounts("227 g")[0]))
        self.assertEqual([a.dimension for a in amounts("5 to 10 more minutes")], ["time"] * 2)

    def test_an_ingredient_added_in_two_goes_is_added_up(self):
        split = RECIPE.replace("@sugar{200%g}", "@sugar{150%g}, then @sugar{50%g}")
        self.assertEqual(check(split), [])
        short = " ".join(check(split.replace("@sugar{50%g}", "@sugar{40%g}")))
        self.assertIn("missing from the recipe: 200 g", short)


class FindSimilar(unittest.TestCase):
    known = [
        Known("baking/a.cook", "Banana bread", "By A, https://www.example.com/banana-bread/"),
        Known("mains/b.cook", "Lentil soup", "Our own"),
    ]

    def test_praise_is_not_part_of_a_dish(self):
        self.assertEqual(similar("The Ultimate Easy Banana Breads", self.known), self.known[:1])

    def test_one_shared_word_of_several_is_not_the_same_dish(self):
        self.assertEqual(similar("Banana cream pie", self.known), [])

    def test_a_link_finds_the_recipe_that_credits_it(self):
        found = similar("https://example.com/banana-bread?utm=x", self.known)
        self.assertEqual(found, self.known[:1])


class FetchSource(unittest.TestCase):
    url = "https://example.com/oat-loaf/"

    def test_page_data_becomes_a_source_the_check_reads(self):
        page = """<script type="application/ld+json">{"@graph": [{"@type": ["Recipe"],
        "name": "Harbour oat loaf", "author": {"name": "A. Cook"}, "recipeYield": ["1", "1 loaf"],
        "recipeIngredient": ["1 1/2 cups (180 g) oat flour", "2 eggs", "&frac12; teaspoon salt",
        "200 g sugar"], "recipeInstructions": [{"@type": "HowToSection", "name": "Loaf",
        "itemListElement": [{"text": "<p>Heat to 350°F.</p>"},
        {"text": "Bake for 40 to 45 minutes."}]}]}]}</script>"""
        text = recipe_text(page, self.url)
        self.assertIn("Author: A. Cook\nLink: https://example.com/oat-loaf/\nYield: 1 loaf", text)
        self.assertIn("Loaf:\nHeat to 350°F.\nBake for", text)
        self.assertEqual(check(source=text), [])

    def test_marked_ingredients_are_read_once_when_there_is_no_page_data(self):
        items = "".join(
            f'<li class="x p-ingredient ingredient">{i}</li>' for i in ("2 eggs", "200 <b>g</b> sugar")
        )
        page = f"<title>Oat loaf</title><ul>{items}</ul><p>Beat well.</p><ul>{items}</ul>"
        self.assertIsNone(recipe_text(page, self.url))
        text = marked_text(page, self.url)
        self.assertIn("Ingredients\n2 eggs\n200 g sugar\n\nInstructions\nBeat well.", text)

    def test_a_page_with_no_recipe_gives_nothing(self):
        self.assertIsNone(marked_text("<p>Subscribe to read.</p>", self.url))


if __name__ == "__main__":
    unittest.main()
