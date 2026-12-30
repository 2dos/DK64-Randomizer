"""Reworked hint compilation based on the core idea of flexible hint type selection."""

from math import ceil, floor

from randomizer.Enums.Items import Items
from randomizer.Enums.Kongs import Kongs
from randomizer.Enums.Levels import Levels
from randomizer.Enums.Locations import Locations
from randomizer.Enums.Maps import Maps
from randomizer.Enums.MoveTypes import MoveTypes
from randomizer.Enums.Regions import Regions
from randomizer.Enums.Settings import (
    ActivateAllBananaports,
    BananaportRando,
    CannonStatus,
    ClimbingStatus,
    FasterChecksSelected,
    HardBossesSelected,
    ItemRandoListSelected,
    KongModels,
    ProgressiveHintItem,
    ShockwaveStatus,
    SlamRequirement,
    WinConditionComplex,
    WrinklyHints,
)
from randomizer.Enums.Types import BarrierItems, Types

from randomizer.CompileHints import ApplyColorToPlandoHint, AssociateHintsWithFlags, GenerateMultipathDict, GenerateMultipathHintMessageForLocation, GetConnectedEntrances, IsMultipathHintTooLong
from randomizer.Enums.HintType import HintType
from randomizer.Enums.HintRegion import HINT_REGION_PAIRING, MEDAL_REWARD_REGIONS, HintRegion
from randomizer.Enums.Transitions import Transitions
from randomizer.Lists.Item import ItemList
from randomizer.Lists.Location import PreGivenLocations, TrainingBarrelLocations
from randomizer.Lists.MapsAndExits import GetMapId
from randomizer.Lists.ShufflableExit import ShufflableExits
from randomizer.Lists.WrinklyHints import (
    GetRegionIdOfLocation,
    HintSet,
    HintTypeInfos,
    UpdateHint,
    all_levels,
    boss_names,
    boss_colors,
    level_colors,
    level_list,
    level_cryptic_helm_isles,
    kong_list,
    kong_cryptic,
    kong_colors,
    colorless_kong_list,
    item_type_names,
    item_type_names_cryptic,
    short_level_list,
    shop_owners,
    joke_hint_list,
    vacation_levels_properties,
)
from randomizer import ItemPool, Spoiler
from randomizer.Patching.Library.Generic import IsDDMSSelected


def CompileHints2(spoiler: Spoiler) -> bool:
    """Generate hints for the given world."""
    # UNRESOLVED RESTRICTIONS:
    # - Not really sure what to do if items are in shops. This has to limit the primary hint type? (no multipath)
    #   - Maybe run the old method?

    chosen_primary_hint_type = spoiler.settings.primary_hint_type
    chosen_filler_hint_types = spoiler.settings.filler_hint_types_selected
    chosen_guaranteed_hint_types = spoiler.settings.guaranteed_hint_types_selected

    # Initial calculations needed for the hint generation process go here
    woth_key_ids = [
        spoiler.LocationList[woth_loc].item for woth_loc in spoiler.woth_locations if ItemList[spoiler.LocationList[woth_loc].item].type == Types.Key and woth_loc in spoiler.woth_paths.keys()
    ]
    key_location_ids = {}
    for location_id, location in spoiler.LocationList.items():
        if location.item in ItemPool.Keys():
            key_location_ids[location.item] = location_id
    useless_locations = CalculateUselessLocations(spoiler)
    multipath_dict_hints, multipath_dict_goals = GenerateMultipathDict(spoiler, useless_locations)

    # Guarantee we have some filler to work with, even if it's joke hints.
    if chosen_filler_hint_types is None or len(chosen_filler_hint_types) == 0:
        chosen_filler_hint_types = [HintType.Joke]
    # Establish initial filler hint weights - these may change as HintSet generations are attempted
    filler_hint_weights = {}
    for hint_type in chosen_filler_hint_types:
        filler_hint_weights[hint_type] = HintTypeInfos[hint_type].default_weight

    hintset_success = False
    best_hintset = None
    attempts = 0
    hint_reroll_cap = 2  # How many times are you willing to reroll a hinted location?
    hint_reroll_chance = 1.0  # What % of the time (from 0-1) do you reroll in conditions that could trigger a reroll?

    while not hintset_success and attempts < 10:
        # Initialize the HintSet for this attempt
        attempts += 1
        hintset = HintSet()
        hintset.expectedDistribution[HintType.Joke] = 0  # We'll need a default just in case we run out of space for some of the other ones
        # Build the distribution for the HintSet, starting by putting all valid hint types within the distribution's keys
        hintset.expectedDistribution[chosen_primary_hint_type] = 0
        for hint_type in chosen_filler_hint_types:
            hintset.expectedDistribution[hint_type] = 0
        for hint_type in chosen_guaranteed_hint_types:
            hintset.expectedDistribution[hint_type] = HintTypeInfos[hint_type].guaranteed_amount

        # Affix amounts for certain guaranteed hints that vary depending on the settings
        # We can't actually place the plando hints yet, but we need to know how many will be placed as this will affect the distribution
        plando_hints_placed = 0
        if spoiler.settings.enable_plandomizer:
            plando_hints_placed = 0
            for loc_id, message in spoiler.settings.plandomizer_dict["hints"].items():
                if message != "":
                    plando_hints_placed += 1
            hintset.expectedDistribution[HintType.Plando] = plando_hints_placed
        if HintType.RequiredKongHint in chosen_guaranteed_hint_types:
            # One Kong hints for each non-starting Kong
            hintset.expectedDistribution[HintType.RequiredKongHint] = 5 - spoiler.settings.starting_kongs_count
        if HintType.RequiredSlamHint in chosen_guaranteed_hint_types:
            # If you start with 2 or more slams, skip the guaranteed slam hint
            starting_slam_count = 0
            for loc in TrainingBarrelLocations.union(PreGivenLocations):
                if spoiler.LocationList[loc].item == Items.ProgressiveSlam:
                    starting_slam_count += 1
            if starting_slam_count < 2:
                hintset.expectedDistribution[HintType.RequiredSlamHint] = 1
        if HintType.RequiredHelmDoorHint in chosen_guaranteed_hint_types:
            if spoiler.settings.crown_door_random:
                hintset.expectedDistribution[HintType.RequiredHelmDoorHint] += 1
            if spoiler.settings.coin_door_random:
                hintset.expectedDistribution[HintType.RequiredHelmDoorHint] += 1
        if HintType.Joke in chosen_guaranteed_hint_types:
            hintset.expectedDistribution[HintType.Joke] = 1

        remaining_hint_space = hintset.hint_cap - sum(hintset.expectedDistribution.values())

        # Next, we need to calculate the hint quantity for the primary hint type
        if chosen_primary_hint_type == HintType.Multipath:
            # Calculate the minimum number of multipath hints - this is done in two parts:
            # First, every key is guaranteed a multipath hint
            min_hint_count = len(woth_key_ids)
            # Next, your win condition dictates some amount of guaranteed path hints
            # K. Rool seeds get a guaranteed hint for each non-trivial phase
            if spoiler.settings.win_condition_spawns_ship:
                # Count the number of non-trivial phases
                min_hint_count += len([kong for kong in spoiler.settings.krool_order if kong in spoiler.krool_paths and len(spoiler.krool_paths[kong]) - len(useless_locations[kong]) > 0])
            if spoiler.settings.HasWinRequirement(WinConditionComplex.req_bean):
                min_hint_count += 1
            # Some win conditions need help finding the camera (if you don't start with it)
            if spoiler.settings.WinReqRequiresCamera() and spoiler.settings.shockwave_status != ShockwaveStatus.start_with:
                camera_location_id = None
                for id, loc in spoiler.LocationList.items():
                    if loc.item in (Items.Camera, Items.CameraAndShockwave):
                        camera_location_id = id
                        break
                # Don't make a Camera path hint if Camera isn't woth
                if camera_location_id in spoiler.woth_paths.keys():
                    min_hint_count += 1

            # The number of multipath hints is:
            # - No larger than the available hint space
            # - Calculated as a percentage of all eligible locations (59%)
            # - At least as large as the minimum number of hints calculated above
            hintset.expectedDistribution[HintType.Multipath] = min(remaining_hint_space, max(len(multipath_dict_hints.keys()) * 0.59, min_hint_count))
            # That percentage likely spits out a decimal - that decimal becomes a % chance to get an extra hint
            rng = spoiler.settings.random.random()
            if hintset.expectedDistribution[HintType.Multipath] % 1 > rng:
                hintset.expectedDistribution[HintType.Multipath] = ceil(hintset.expectedDistribution[HintType.Multipath])
            else:
                hintset.expectedDistribution[HintType.Multipath] = floor(hintset.expectedDistribution[HintType.Multipath])
            # If we somehow have more multipath hints than there are locations, cap it (this should be impossible)
            if hintset.expectedDistribution[HintType.Multipath] >= len(multipath_dict_hints.keys()):
                hintset.expectedDistribution[HintType.Multipath] = len(multipath_dict_hints.keys())

        if chosen_primary_hint_type == HintType.ItemHinting:
            # Relatively simple here, just fill the remaining space with item hinting hints
            hintset.expectedDistribution[HintType.ItemHinting] = remaining_hint_space
            # Well it's not quite so simple. Now we need to pick the items to be hinted. We do this now so we know we have enough to fill the hint space.
            # We have at most 35 doors, we have to prioritize what item hints go in the doors.
            # List of locations to hint IN ORDER, starting from placing index 0 first, 1 second, and so on
            item_region_locations_to_hint = []
            kongs_to_hint = [kong for kong in ItemPool.Kongs(spoiler.settings) if ItemPool.GetKongForItem(kong) not in spoiler.settings.starting_kong_list]
            if spoiler.settings.shuffle_items and Types.Key in spoiler.settings.shuffled_location_types:
                item_region_locations_to_hint.extend([key_loc for key_loc in key_location_ids.values()])  # Keys you don't start with
                if spoiler.settings.key_8_helm and Locations.HelmKey in item_region_locations_to_hint:  # You may know that Key 8 is in Helm and that's pointless to hint
                    item_region_locations_to_hint.remove(Locations.HelmKey)
            # Determine what moves are hintable
            all_hintable_moves = ItemPool.AllKongMoves() + ItemPool.TrainingBarrelAbilities() + kongs_to_hint
            if spoiler.settings.shockwave_status != ShockwaveStatus.start_with:
                all_hintable_moves.extend(ItemPool.ShockwaveTypeItems(spoiler.settings))
            if spoiler.settings.climbing_status != ClimbingStatus.normal:
                all_hintable_moves.extend(ItemPool.ClimbingAbilities())
            if spoiler.settings.cannon_status != CannonStatus.normal:
                all_hintable_moves.extend(ItemPool.CannonAbilities())
            if spoiler.settings.shuffle_items:
                if Types.Bean in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.append(Items.Bean)
                if Types.Cranky in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.append(Items.Cranky)
                if Types.Funky in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.append(Items.Funky)
                if Types.Candy in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.append(Items.Candy)
                if Types.Snide in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.append(Items.Snide)
                if Types.FungiTime in spoiler.settings.shuffled_location_types:
                    all_hintable_moves.extend([Items.Day, Items.Night])
            optional_hintable_locations = []
            slam_locations = []
            # Loop through all locations, finding the location of all of these hintable moves
            for id, location in spoiler.LocationList.items():
                # Note the location of slams - these will always be at least optionally hintable and sometimes required to be hinted
                if location.item == Items.ProgressiveSlam:
                    slam_locations.append(id)
                # Never hint training moves for obvious reasons
                if location.type in (Types.TrainingBarrel, Types.PreGivenMove, Types.Climbing, Types.Cannons, Types.Cranky, Types.Funky, Types.Candy, Types.Snide, Types.FungiTime):
                    continue
                # If it's a woth item, it must be hinted so put it in the list
                if id in spoiler.woth_locations:
                    if location.item in kongs_to_hint:
                        item_region_locations_to_hint.insert(0, id)
                    elif location.item in all_hintable_moves:
                        item_region_locations_to_hint.append(id)
                # To be hintable, it can't be a starting move
                elif location.item in all_hintable_moves:
                    optional_hintable_locations.append(id)
            # Sort the locations we plan on hinting by the number of doors they have available - this should roughly place hints in order of importance
            item_region_locations_to_hint.sort(key=lambda loc_id: (len(spoiler.accessible_hints_for_location[loc_id]) if loc_id in spoiler.accessible_hints_for_location.keys() else 10000))
            # If there's room, always hint a slam if we haven't hinted one already
            hinted_slam_locations = [
                loc for loc in slam_locations if loc in item_region_locations_to_hint or spoiler.LocationList[loc].type in (Types.TrainingBarrel, Types.PreGivenMove, Types.Climbing, Types.Cannons)
            ]
            if len(item_region_locations_to_hint) < hintset.expectedDistribution[HintType.ItemHinting] and len(hinted_slam_locations) < 2:
                loc_to_hint = spoiler.settings.random.choice([loc for loc in slam_locations if loc not in hinted_slam_locations])
                item_region_locations_to_hint.append(loc_to_hint)
                optional_hintable_locations.remove(loc_to_hint)
            # Fill with other random move locations as best as we can
            spoiler.settings.random.shuffle(optional_hintable_locations)
            while len(item_region_locations_to_hint) < hintset.expectedDistribution[HintType.ItemHinting] and len(optional_hintable_locations) > 0:
                item_region_locations_to_hint.append(optional_hintable_locations.pop())
            # If there's so many WotH things we can't hint them all, some WotH things will go unhinted. Unlucky.
            if len(item_region_locations_to_hint) > hintset.expectedDistribution[HintType.ItemHinting]:
                too_many_count = len(item_region_locations_to_hint) - hintset.expectedDistribution[HintType.ItemHinting]
                # That said, whatever goes unhinted probably shouldn't be something important
                less_important_location_ids = []
                for loc_id in item_region_locations_to_hint:
                    # Don't remove hints to Kongs or Keys - the rest is fair game
                    if ItemList[spoiler.LocationList[loc_id].item].type not in (Types.Kong, Types.Key):
                        less_important_location_ids.append(loc_id)
                # Randomly remove some of them so we don't bias towards early/late items - if you miss it, unlucky
                spoiler.settings.random.shuffle(less_important_location_ids)
                while too_many_count > 0:
                    # If we can, remove less important moves first
                    if len(less_important_location_ids) > 0:
                        item_region_locations_to_hint.remove(less_important_location_ids.pop())
                    # Otherwise, tough luck - this is probably just for plando though
                    else:
                        removed_hint = spoiler.settings.random.choice(item_region_locations_to_hint)
                        item_region_locations_to_hint.remove(removed_hint)
                    too_many_count -= 1
            # If you start with a ton of moves, there may be only a handful of things to hint
            if len(item_region_locations_to_hint) < hintset.expectedDistribution[HintType.ItemHinting]:
                hintset.expectedDistribution[HintType.ItemHinting] = len(item_region_locations_to_hint)

        remaining_hint_space = hintset.hint_cap - sum(hintset.expectedDistribution.values())

        # We want to guarantee at least one of each chosen filler hint the user requested
        if remaining_hint_space > len(chosen_filler_hint_types):
            for hint_type in chosen_filler_hint_types:
                hintset.expectedDistribution[hint_type] = 1
                remaining_hint_space = hintset.hint_cap - sum(hintset.expectedDistribution.values())

        # If we're under the cap, fill with filler hints, proportional to their weights
        if remaining_hint_space > 0:
            expected_amounts = {}
            total_filler_weight = sum(filler_hint_weights.values())
            for hint_type in chosen_filler_hint_types:
                weight = filler_hint_weights[hint_type]
                expected_amounts[hint_type] = (weight / total_filler_weight) * remaining_hint_space
                hintset.expectedDistribution[hint_type] += floor(expected_amounts[hint_type])
                expected_amounts[hint_type] -= hintset.expectedDistribution[hint_type]  # This cuts off the whole number, leaving only the decimal
            # Because of the flooring, we may have some remaining hint space to fill - fill it with the most "deserving" hint types, based on that trailing decimal
            remaining_hint_space = hintset.hint_cap - sum(hintset.expectedDistribution.values())
            sorted_hint_types = sorted(expected_amounts.keys(), key=lambda hint_type: expected_amounts[hint_type], reverse=True)
            while remaining_hint_space > 0:
                # Sort the hint types by how much of their expected amount is unfilled, descending
                for hint_type in sorted_hint_types:
                    if remaining_hint_space <= 0:
                        break
                    hintset.expectedDistribution[hint_type] += 1
                    remaining_hint_space -= 1

        # At last we can begin placing hints:
        # Plando hints must be placed first, as they have a designated location and message
        if spoiler.settings.enable_plandomizer:
            plando_hints_placed = 0
            for loc_id, message in spoiler.settings.plandomizer_dict["hints"].items():
                if message != "":
                    final_message = ApplyColorToPlandoHint(message)
                    location = spoiler.LocationList[int(loc_id)]
                    hint_location = [hint_loc for hint_loc in hintset.hints if hint_loc.level == location.level and hint_loc.kong == location.kong][0]  # Matches exactly one hint
                    UpdateHint(hint_location, final_message)
                    hint_location.hint_type = HintType.Plando

        # The required slam hint must go in a very specific door on progressive hints, so it must be placed first. Fortunately we're not likely to get conflicts for this door
        if HintType.RequiredSlamHint in hintset.expectedDistribution and hintset.expectedDistribution[HintType.RequiredSlamHint] > 0:
            # If we're using hint doors, put it on a random hint door
            hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)

            # # If we're using progressive hints, put it on the last hint -- DEPRECATED: Many settings need the slam hint sooner than the last hint
            # if spoiler.settings.progressive_hint_item != ProgressiveHintItem.off:
            #     hint_location = [hint for hint in hintset.hints if hint.level == Levels.CreepyCastle and hint.kong == Kongs.chunky][0]
            #     if hint_location.hint_type == HintType.Plando:
            #         hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)

            # If hint_location is none, then there's no room for the slam hint. This is very likely plando's fault and intentionally done.
            if hint_location is not None:
                # Loop through locations looking for the slams - from prior calculations we can guarantee there are at least two in non-starting move locations
                slam_levels = []
                for id, location in spoiler.LocationList.items():
                    if location.item == Items.ProgressiveSlam and id not in PreGivenLocations and id not in TrainingBarrelLocations:  # Ignore anything pre-given
                        if location.level not in slam_levels:
                            slam_levels.append(location.level)
                slam_levels.sort(key=lambda level: level.value)  # Sort the slam levels by vanilla level order so as to disguise any information from the traversal
                # Assemble a hint that resembles the microhint - only hint the levels the slams are in
                slam_text_entries = [f"{level_colors[x]}{level_list[x]}{level_colors[x]}" for x in slam_levels]
                slam_text = " or ".join(slam_text_entries)
                message = f"Still looking for some \x04super slam strength?\x04 Try looking in {slam_text}."
                hint_location.hint_type = HintType.RequiredSlamHint
                UpdateHint(hint_location, message)

        # Item rando kong hints are required and highly restrictive, only hinted to free kongs before (or as) the location is available
        if HintType.RequiredKongHint in hintset.expectedDistribution and hintset.expectedDistribution[HintType.RequiredKongHint] > 0:
            placed_requiredkonghints = 0
            # The length of this list should match hintset.expectedDistribution[HintType.RequiredKongHint]
            kong_location_ids = [id for id, location in spoiler.LocationList.items() if location.item in (Items.Donkey, Items.Diddy, Items.Lanky, Items.Tiny, Items.Chunky)]
            for kong_location_id in kong_location_ids:
                # In some rare circumstances, you may not have enough hints allocated for all kongs - whoever you missed a hint for is sad and you should feel bad
                if placed_requiredkonghints >= hintset.expectedDistribution[HintType.RequiredKongHint]:
                    break
                kong_location = spoiler.LocationList[kong_location_id]
                hint_options = []
                # Attempt to find a door that will be accessible before the Kong
                if kong_location_id in spoiler.accessible_hints_for_location.keys():  # This will fail if the Kong is not WotH
                    hint_options = hintset.getHintLocationsForAccessibleHintItems(spoiler.accessible_hints_for_location[kong_location_id])  # This will return [] if there are no hint doors available
                if len(hint_options) > 0:
                    hint_location = spoiler.settings.random.choice(hint_options)
                # If there are no doors available early (very rare) or the Kong is not WotH (obscenely rare) then just get a random one. Tough luck.
                else:
                    if spoiler.settings.progressive_hint_item != ProgressiveHintItem.off:  # In progressive hints we'll still stick the hint in the first 20 hints
                        hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random, levels=[Levels.JungleJapes, Levels.AngryAztec, Levels.FranticFactory, Levels.GloomyGalleon])
                    else:
                        hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                hintset.globally_hinted_location_ids.append(kong_location_id)
                freeing_kong_name = kong_list[kong_location.kong]
                if spoiler.settings.wrinkly_hints == WrinklyHints.cryptic:
                    level_name = "\x08" + spoiler.settings.random.choice(level_cryptic_helm_isles[kong_location.level]) + "\x08"
                else:
                    level_name = level_colors[kong_location.level] + level_list[kong_location.level] + level_colors[kong_location.level]
                freed_kong = kong_list[ItemPool.GetKongForItem(kong_location.item)]
                message = ""
                if kong_location.type in item_type_names.keys():
                    location_name = item_type_names[kong_location.type]
                    if spoiler.settings.wrinkly_hints == WrinklyHints.cryptic:
                        location_name = "\x06" + spoiler.settings.random.choice(item_type_names_cryptic[kong_location.type]) + "\x06"
                    message = f"{freed_kong} is held by {location_name} in {level_name}."
                elif kong_location.type == Types.Shop:
                    message = f"{freed_kong} can be bought in {level_name}."
                elif freeing_kong_name == freed_kong:
                    grammar = "himself"
                    if kong_location.kong == Kongs.tiny:
                        grammar = "herself"
                    message = f"{freeing_kong_name} can be found by {grammar} in {level_name}? How odd..."
                else:
                    message = f"{freed_kong} can be found by {freeing_kong_name} in {level_name}."
                hint_location.related_location = kong_location_id
                hint_location.hint_type = HintType.RequiredKongHint
                UpdateHint(hint_location, message)
                placed_requiredkonghints += 1

        # Item region hints take up a ton of hint doors, and some hints have restrictions on placement
        if HintType.ItemHinting in hintset.expectedDistribution and hintset.expectedDistribution[HintType.ItemHinting] > 0:
            # This array is arranged in such a way as to place the more important items to hint (kongs, keys, woth moves) first
            for loc_id in item_region_locations_to_hint:
                hint_location = None
                # If this hint does have hint door restrictions, attempt to abide by them. Items placed earlier are more likely to have restrictions, hence the rough order of hint placement.
                if loc_id in spoiler.accessible_hints_for_location.keys():
                    hint_options = hintset.getHintLocationsForAccessibleHintItems(spoiler.accessible_hints_for_location[loc_id])
                    if len(hint_options) > 0:
                        hint_location = spoiler.settings.random.choice(hint_options)
                # If this location's goals do not restrict hint door location OR all the restricted hint door options are taken (staggeringly unlikely), get a random hint door
                if hint_location is None or len(hint_options) == 0:
                    level_limit = None
                    # Limit our level options to the first 4 if we're on progressive hints and this is a Kong
                    if ItemList[spoiler.LocationList[loc_id].item].type == Types.Kong and spoiler.settings.progressive_hint_item != ProgressiveHintItem.off:
                        level_limit = [Levels.JungleJapes, Levels.AngryAztec, Levels.FranticFactory, Levels.GloomyGalleon]
                    hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random, levels=level_limit)
                location = spoiler.LocationList[loc_id]
                item = ItemList[location.item]
                item_color = kong_colors[item.kong]  # Color based on the Kong of the item
                if item.type == Types.Key:  # Except Keys are gold
                    item_color = kong_colors[Kongs.donkey]
                elif item.type == Types.Kong:  # Kong items are any kong items, but these make more intuitive sense as their respective color
                    item_color = kong_colors[ItemPool.GetKongForItem(location.item)]
                item_name = item.name
                # In advanced item hinting hints, hint a category of the item, not the exact item.
                if spoiler.settings.wrinkly_hints == WrinklyHints.item_hinting_advanced:
                    if item.type == Types.Kong:
                        item_name = "kongs"
                        item_color = kong_colors[Kongs.donkey]  # Genericize the color to be even more vague
                    elif item.type == Types.Key:
                        item_name = "keys"
                    elif item.type == Types.Shockwave:
                        item_name = "fairy moves"
                        item_color = "\x06"
                    elif item.type in (Types.TrainingBarrel, Types.Climbing, Types.Cannons):
                        item_name = "training moves"
                    elif item.type in (Types.Cranky, Types.Funky, Types.Candy, Types.Snide):
                        item_name = "shopkeepers"
                    elif item.type == Types.FungiTime:
                        item_name = "time items"
                    elif item.type == Types.Shop:
                        if item.kong == Kongs.any:
                            item_name = "shared kong moves"
                        else:
                            # 50/50 chance for kong moves to either...
                            coin_flip = spoiler.settings.random.choice([1, 2])
                            if coin_flip == 1:
                                # Hint the kong the move belongs to
                                item_name = colorless_kong_list[item.kong] + " moves"
                            else:
                                # Hint the type of move it is
                                item_color = kong_colors[Kongs.donkey]  # Genericize the color to be even more vague
                                if item.movetype == MoveTypes.Guns:
                                    item_name = "guns"
                                elif item.movetype == MoveTypes.Instruments:
                                    item_name = "instruments"
                                elif location.item in (
                                    Items.GorillaGrab,
                                    Items.ChimpyCharge,
                                    Items.Orangstand,
                                    Items.PonyTailTwirl,
                                    Items.PrimatePunch,
                                ):
                                    item_name = "active kong moves"
                                elif location.item in (
                                    Items.StrongKong,
                                    Items.RocketbarrelBoost,
                                    Items.OrangstandSprint,
                                    Items.MiniMonkey,
                                    Items.HunkyChunky,
                                ):
                                    item_name = "kong barrel moves"
                                elif location.item in (
                                    Items.BaboonBlast,
                                    Items.SimianSpring,
                                    Items.BaboonBalloon,
                                    Items.Monkeyport,
                                    Items.GorillaGone,
                                ):
                                    item_name = "kong pad moves"
                message = f"Looking for {item_color}{item_name}{item_color}?"
                # If this hint tries to offer help finding Krusha, make sure to get his name right
                if item.type == Types.Kong and spoiler.settings.wrinkly_hints != WrinklyHints.item_hinting_advanced:
                    settings_values = [
                        spoiler.settings.kong_model_dk,
                        spoiler.settings.kong_model_diddy,
                        spoiler.settings.kong_model_lanky,
                        spoiler.settings.kong_model_tiny,
                        spoiler.settings.kong_model_chunky,
                    ]
                    for index, val in enumerate(settings_values):
                        if val == KongModels.krusha:
                            if ItemPool.GetKongForItem(location.item) == index:
                                message = message.replace(item.name, "Krusha")
                # Two options for hinting the location, do a coin flip
                coin_flip = spoiler.settings.random.choice([1, 2])
                if coin_flip == 1:
                    # Option A: hint the region the item is in
                    region = spoiler.RegionList[GetRegionIdOfLocation(spoiler, loc_id)]
                    if not region.isCBRegion():
                        hinted_location_text = level_colors[region.level] + region.getHintRegionName() + level_colors[region.level]
                        message += f" Try looking in the {hinted_location_text}."
                    else:
                        hinted_location_text = level_colors[region.level] + level_list[location.level] + level_colors[region.level]
                        message += f" Try collecting colored bananas in {hinted_location_text}."
                else:
                    # Option B: hint the kong + level the item is in, using similar systems as other hints to instead hint kasplats/shops/specific types of items
                    level_color = level_colors[location.level]
                    if location.type in item_type_names.keys():
                        message += f" Seek {item_type_names[location.type]} in {level_color}{level_list[location.level]}{level_color}."
                    elif location.type == Types.Shop:
                        message += f" Seek shops in {level_color}{level_list[location.level]}{level_color}."
                    else:
                        message += f" Try looking in {level_color}{level_list[location.level]}{level_color} with {kong_list[location.kong]}."
                hint_location.related_location = loc_id
                hint_location.hint_type = HintType.ItemHinting
                UpdateHint(hint_location, message)

        # Multipath hints have some complicated restrictions on placement
        if HintType.Multipath in hintset.expectedDistribution and hintset.expectedDistribution[HintType.Multipath] > 0:
            hinted_path_locations = []
            # Ensure one location from each key's path is to be hinted to guarantee that goal gets a hint
            for key_id in woth_key_ids:
                # Determine if any location we're already hinting is on the path to this key
                hinted_locations_on_this_path = set(spoiler.woth_paths[key_location_ids[key_id]]) & set(hinted_path_locations)
                # If we haven't hinted anything on this path, pick something
                if not any(hinted_locations_on_this_path):
                    location_options = [loc for loc in spoiler.woth_paths[key_location_ids[key_id]] if loc in multipath_dict_hints.keys()]
                    # If there are no valid options, that means everything on this path is either worthless to hint or already hinted, so we're good
                    if len(location_options) != 0:
                        # Otherwise pick a random location on this path - this guarantees each Key has at least one hint in its direction
                        location_to_hint = spoiler.settings.random.choice(location_options)
                        hinted_path_locations.append(location_to_hint)
            # If K. Rool is our goal, do the same with K. Rool phases
            if spoiler.settings.win_condition_spawns_ship:
                for kong in spoiler.krool_paths.keys():
                    # Determine if any location we're already hinting is on the path to this phase of K. Rool
                    hinted_locations_on_this_path = set(spoiler.krool_paths[kong]) & set(hinted_path_locations)
                    # If we haven't hinted anything on this path, pick something
                    if not any(hinted_locations_on_this_path):
                        location_options = [loc for loc in spoiler.krool_paths[kong] if loc in multipath_dict_hints.keys()]
                        # If there are no valid options, that means everything on this path is worthless to hint/already hinted or there's nothing on the path at all (Donkey...) so we're good
                        if len(location_options) != 0:
                            # Otherwise pick a random location on this path - this guarantees each K. Rool phase has at least one hint in its direction
                            location_to_hint = spoiler.settings.random.choice(location_options)
                            hinted_path_locations.append(location_to_hint)
            # If the camera is critical to the win condition, guarantee one path hint for it
            if spoiler.settings.WinReqRequiresCamera() and spoiler.settings.shockwave_status != ShockwaveStatus.start_with:
                # Find the camera's location
                camera_location_id = None
                for location_id in multipath_dict_hints.keys():
                    if spoiler.LocationList[location_id].item in (Items.Camera, Items.CameraAndShockwave):
                        camera_location_id = location_id
                        break
                # If we found the camera in a hintable location, ensure that we have at least one hint for it
                if camera_location_id is not None:
                    # Determine if any location we're already hinting is on the path to the camera
                    hinted_locations_on_this_path = set(spoiler.woth_paths[camera_location_id]) & set(hinted_path_locations)
                    # If we haven't hinted anything on this path, pick something
                    if not any(hinted_locations_on_this_path):
                        location_options = [loc for loc in spoiler.woth_paths[camera_location_id] if loc in multipath_dict_hints.keys()]
                        # If there are no valid options, that means everything on this path is worthless to hint (but I don't think the camera interacts with this)
                        if len(location_options) != 0:
                            # Otherwise pick a random location on this path - this guarantees the camera has at least one hint in its direction
                            location_to_hint = spoiler.settings.random.choice(location_options)
                            hinted_path_locations.append(location_to_hint)
            # If we attempt to hint more locations than the distribution allows for, we'll error
            # This should only happen if we're plandoing a ton of hints
            if len(hinted_path_locations) > hintset.expectedDistribution[HintType.Multipath]:
                # We have to randomly choose from what we want to hint - if this culls some endpoints out of being hinted, so be it
                hinted_path_locations = spoiler.settings.random.sample(hinted_path_locations, hintset.expectedDistribution[HintType.Multipath])
            # pick randomly from remaining locations in the keys to the multipath dict
            while len(hinted_path_locations) < hintset.expectedDistribution[HintType.Multipath]:
                location_to_hint = spoiler.settings.random.choice([loc for loc in multipath_dict_hints.keys() if loc not in hinted_path_locations])
                hinted_path_locations.append(location_to_hint)
            # When placing hints, go from start to finish by woth_locations - this *roughly* places hints in most-restricted to least-restricted order
            for loc in spoiler.woth_locations:
                if loc not in hinted_path_locations:
                    continue
                hint_location = None
                # When choosing hint location, consider ALL goals when restricting location choice
                goal_hint_options = set()  # This represents the set of accessible hint items without acquiring any goals this item is on the path to
                for goal_location in [goal for goal in multipath_dict_goals[loc] if goal in spoiler.accessible_hints_for_location.keys()]:
                    if len(goal_hint_options) == 0:
                        goal_hint_options = set(spoiler.accessible_hints_for_location[goal_location])
                    else:
                        goal_hint_options = goal_hint_options & set(spoiler.accessible_hints_for_location[goal_location])
                # The best hint doors for this item are the ones that are accessible without this item
                # It isn't necessary to put the hint in one of these, as you still receive valuable information from a multipath hint either way,
                # but it is much nicer to the player to put the hint in an accessible door
                premier_hint_location_options = hintset.getHintLocationsForAccessibleHintItems(spoiler.accessible_hints_for_location[loc])
                if len(premier_hint_location_options) > 0:
                    hint_location = spoiler.settings.random.choice(premier_hint_location_options)
                # If there isn't a premier hint location available, we should still respect this location's goals
                elif len(goal_hint_options) > 0:
                    hint_options = hintset.getHintLocationsForAccessibleHintItems(goal_hint_options)
                    if len(hint_options) > 0:
                        hint_location = spoiler.settings.random.choice(hint_options)
                # If this the previous approach failed to get a hint door (staggeringly unlikely) or the item doesn't lock any goals, get a random hint door
                if hint_location is None:
                    hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)

                hintset.globally_hinted_location_ids.append(loc)
                region = spoiler.RegionList[GetRegionIdOfLocation(spoiler, loc)]
                message = GenerateMultipathHintMessageForLocation(spoiler, loc, region, multipath_dict_hints)
                hint_location.related_location = loc
                hint_location.related_hint_region_id = region.hint_name
                hint_location.hint_type = HintType.Multipath
                UpdateHint(hint_location, message)
                if IsMultipathHintTooLong(message):
                    hint_location.short_hint = GenerateMultipathHintMessageForLocation(spoiler, loc, region, multipath_dict_hints, shortenText=True)

        if HintType.EntranceV2 in hintset.expectedDistribution and hintset.expectedDistribution[HintType.EntranceV2] > 0:
            # Dictionaries of exceptions for locations and regions that have to be handled with care
            location_exceptions = {
                # Japes Diddy Top of Mountain cares much more about the Mine than Japes Main
                Locations.JapesDiddyMountain: [Regions.Mine, Maps.JapesMountain],
                # Forest Diddy Winch naturally needs to find the Winch room very badly rather than Forest Main
                Locations.ForestDiddyCagedBanana: [Regions.WinchRoom, Maps.ForestWinchRoom],
                # Forest Donkey Mill needs to find the Grinder Room rather than Forest Main
                Locations.ForestDonkeyMill: [Regions.GrinderRoom, Maps.ForestMillFront],
            }
            # If the Arcade GB isn't on the blast course, it's in the Arcade region and can be entrance hinted
            if not spoiler.LogicVariables.checkFastCheck(FasterChecksSelected.factory_arcade_round_1):
                location_exceptions[Locations.FactoryDonkeyDKArcade] = [Regions.FactoryArcadeTunnel, Maps.FranticFactory]
            # If it is on, then it's on the blast course - this exception will make it unhintable
            else:
                location_exceptions[Locations.FactoryDonkeyDKArcade] = [Regions.FactoryBaboonBlast, Maps.FactoryBaboonBlast]
            region_exceptions = {
                # Most Galleon ships share a Map but have segmented sections. We want to be sure we're looking for the correct transition for each check.
                Regions.TinyShip: [Transitions.GalleonTinyToShipyard],
                Regions.LankyShip: [Transitions.GalleonLankyToShipyard],
                Regions.BongosShip: [Transitions.GalleonBongosToShipyard],
                Regions.SaxophoneShip: [Transitions.GalleonSaxophoneToShipyard],
                Regions.GuitarShip: [Transitions.GalleonGuitarToShipyard],
                Regions.TromboneShip: [Transitions.GalleonTromboneToShipyard],
                Regions.TriangleShip: [Transitions.GalleonTriangleToShipyard],
                # The Castle Museum Map is segmented by glass walls. Different regions of the Museum care about different transitions.
                Regions.Museum: [Transitions.CastleMuseumToMain],
                Regions.MuseumBehindGlass: [Transitions.CastleMuseumToBallroom, Transitions.CastleMuseumToCarRace],
                # The Arcade region doesn't contain the transition that leads into it because the transition needed dedicated climbing logic for the pole.
                Regions.FactoryArcadeTunnel: [Transitions.FactoryArcadeToStorage],
            }
            # These are the maps we classify as "connectors" - they are regions with exactly two entrances
            connector_maps = {
                Maps.TrainingGrounds: [Regions.TrainingGrounds],
                Maps.JungleJapesLobby: [Regions.JungleJapesLobby],
                Maps.AngryAztecLobby: [Regions.AngryAztecLobby],
                Maps.FranticFactoryLobby: [Regions.FranticFactoryLobby],
                Maps.GloomyGalleonLobby: [Regions.GloomyGalleonLobby, Regions.GloomyGalleonLobbyEntrance],
                Maps.FungiForestLobby: [Regions.FungiForestLobby],
                Maps.CrystalCavesLobby: [Regions.CrystalCavesLobby],
                Maps.CreepyCastleLobby: [Regions.CreepyCastleLobby],
                Maps.HideoutHelmLobby: [Regions.HideoutHelmLobby, Regions.HideoutHelmLobbyPastVines],
                Maps.ForestMillFront: [Regions.GrinderRoom],  # The Mini entrance counts
                Maps.CastleMuseum: [Regions.MuseumBehindGlass],  # Weird, but technically a connector between MP and Mini entrances
                Maps.CastleBallroom: [Regions.Ballroom],  # Also weird, as one side is all-kong and the other side is a MP pad
                Maps.CastleCrypt: [Regions.Crypt, Regions.CryptDonkeyRoom],  # Similar to Ballroom, just replace MP pad with a Coconut + Grab locked door
                Maps.JapesMountain: [Regions.Mine],  # If Diddy Minecart is WotH, we want to hint the way to get into the mountain, not the Minecart entrance
                # These are not real connectors, as one of their entrances is a one-way ticket to zilch
                # Maps.CastleGreenhouse: [Regions.Greenhouse],  # Always kicks you out to Castle Main
                # Maps.CastleTree: [Regions.CastleTree],  # Always kicks you out to Castle Main
                # These larger connectors have enough entrances it should be somewhat less painful to have to find them for a hinted entrance there
                # Maps.ForestMillBack: [Regions.MillChunkyTinyArea],
                # Maps.ForestGiantMushroom: [Regions.MushroomLower, Regions.MushroomLowerMid, Regions.MushroomMiddle, Regions.MushroomUpperMid, Regions.MushroomUpper, Regions.MushroomNightDoor],
                # Maps.CastleUpperCave: [Regions.UpperCave],
                # Maps.CastleLowerCave: [Regions.LowerCave],
            }
            # If warps are pre-activated and cross-map, we can't treat the Castle Crypt as a connector because you are decently likely to just warp into it.
            if spoiler.settings.activate_all_bananaports == ActivateAllBananaports.all and spoiler.settings.bananaport_rando in (BananaportRando.crossmap_coupled, BananaportRando.crossmap_decoupled):
                del connector_maps[Maps.CastleCrypt]
            # First identify which maps contain WotH items - some maps are more interesting than others
            isolated_interesting_transitions = []
            # Lists to prevent duplicate entrance hints from existing
            tracked_maps = []
            tracked_regions = []
            priority_transition_to_helm = None
            for woth_location_id in spoiler.woth_locations:
                location = spoiler.LocationList[woth_location_id]
                # If Helm is not shuffled, Helm is not an interesting map - we know where it is
                if location.level == Levels.HideoutHelm and not spoiler.settings.shuffle_helm_location:
                    continue
                # Some locations are exceptions to their own positioning due to other circumstances - see the dict for details
                if woth_location_id in location_exceptions.keys():
                    region_id = location_exceptions[woth_location_id][0]
                    woth_map = location_exceptions[woth_location_id][1]
                # For every other normal location...
                else:
                    # These types of locations (Helm locations are special) don't have a single map, so they don't really work for what we're trying to go for here
                    if location.level != Levels.HideoutHelm and location.type in (
                        Types.Shop,  # TODO: Investigate the feasibility of hinting shops if they're outside of the level's main map (while still taking into consideration shop location shuffle)
                        Types.Medal,
                        Types.HalfMedal,
                        Types.Key,
                        Types.RarewareCoin,
                        Types.TrainingBarrel,
                        Types.PreGivenMove,
                        Types.Cranky,
                        Types.Funky,
                        Types.Candy,
                        Types.Snide,
                        Types.FungiTime,
                        Types.Constant,
                        Types.IslesMedal,
                        Types.Climbing,
                        Types.Cannons,
                    ):
                        continue
                    region_id = GetRegionIdOfLocation(spoiler, woth_location_id)
                    woth_map = GetMapId(spoiler.settings, region_id)
                # Ignore the main map of each level, these should be fairly straightforward to find - mind the exceptions!
                main_level_maps = (
                    Maps.Isles,
                    Maps.JungleJapes,
                    Maps.AngryAztec,
                    Maps.FranticFactory,
                    Maps.GloomyGalleon,
                    Maps.FungiForest,
                    Maps.CrystalCaves,
                    Maps.CreepyCastle,
                )
                # One exception: the Arcade is effectively an isolated loading zone within the main map of Factory
                if woth_map in main_level_maps and region_id != Regions.FactoryArcadeTunnel:
                    continue
                # Blast maps all happen to be contained in the main map of the respective level
                if woth_map in (
                    Maps.JapesBaboonBlast,
                    Maps.AztecBaboonBlast,
                    Maps.FactoryBaboonBlast,
                    Maps.GalleonBaboonBlast,
                    Maps.ForestBaboonBlast,
                    Maps.CavesBaboonBlast,
                    Maps.CastleBaboonBlast,
                ):
                    continue
                # If warps are pre-activated and cross-map, you might enter the Castle Crypt or the Llama Temple via the warps, and those transitions aren't hintable.
                if spoiler.settings.activate_all_bananaports == ActivateAllBananaports.all and spoiler.settings.bananaport_rando in (
                    BananaportRando.crossmap_coupled,
                    BananaportRando.crossmap_decoupled,
                ):
                    # Best to not entrance hint these maps in those worlds just in case.
                    if woth_map in (Maps.CastleCrypt, Maps.AztecLlamaTemple):
                        continue
                # Avoid hinting the same map section twice
                if woth_map in tracked_maps and (region_id in tracked_regions or region_id not in region_exceptions.keys()):
                    continue
                hint_candidate_entrances = []
                # Find all the transitions that lead to this Map. Some regions need to target specific transitions within the Map.
                target_transitions = []
                if region_id in region_exceptions.keys():
                    # If this WotH Region triggers the exception protocol, only very specific entrances are considered to be connected
                    target_transitions = region_exceptions[region_id]
                connected_entrances = GetConnectedEntrances(spoiler, woth_map, target_transitions)
                # In coupled LZR, getting a connector's entrance hinted isn't really helpful, as you still have to find the connector
                if not spoiler.settings.decoupled_loading_zones:
                    # So far we're one layer in - find any entrances that come from connectors
                    entrances_sourced_from_connectors = []
                    for transitionId in connected_entrances:
                        exit = ShufflableExits[transitionId]
                        sourceMap = GetMapId(spoiler.settings, exit.region)
                        # If this location's source is a connector, note it down to find a transition to a non-connector map
                        if sourceMap in connector_maps.keys() and exit.region in connector_maps[sourceMap]:
                            entrances_sourced_from_connectors.append(transitionId)
                        # If not, it's a more relevant entrance to hint for this region
                        else:
                            hint_candidate_entrances.append(transitionId)
                    # If any of our connections came from a connector, we have to go arbitrarily deeper until we find it
                    seenMaps = [woth_map]
                    while any(entrances_sourced_from_connectors):
                        # Repeat the same process as we did for the woth_map
                        transitionId = entrances_sourced_from_connectors.pop()
                        exit = ShufflableExits[transitionId]
                        sourceMap = GetMapId(spoiler.settings, exit.region)
                        # Find all connected entrances, keeping in mind the specific transitions some regions need to track down
                        target_transitions = []
                        if exit.region in region_exceptions.keys():
                            target_transitions = region_exceptions[exit.region]
                        deeper_connected_entrances = GetConnectedEntrances(spoiler, sourceMap, target_transitions)
                        # Check if any of these entrances also lead to connectors
                        for deeper_transitionId in deeper_connected_entrances:
                            deeper_exit = ShufflableExits[deeper_transitionId]
                            deeperMap = GetMapId(spoiler.settings, deeper_exit.region)
                            # New to this second-level checking: make sure we're not potentially returning to any map we've already checked, this would make a loop
                            if deeperMap in seenMaps:
                                continue
                            # If the deeper transition's source is a connector, WE HAVE TO GO DEEPER
                            if deeperMap in connector_maps.keys() and deeper_exit.region in connector_maps[deeperMap]:
                                entrances_sourced_from_connectors.append(deeper_transitionId)
                            # If not, it's a more relevant entrance to hint for our woth location
                            else:
                                hint_candidate_entrances.append(deeper_transitionId)
                        seenMaps.append(sourceMap)
                else:
                    hint_candidate_entrances = connected_entrances
                tracked_maps.append(woth_map)
                tracked_regions.append(region_id)
                # If Helm is eligible to be hinted, we may want to guarantee it gets hinted - note that Helm only ever has one entry transition
                # We always want to hint Helm in worlds where we know Key 8 is in Helm and that it is required
                if location.level == Levels.HideoutHelm and spoiler.settings.key_8_helm and Locations.HelmKey in spoiler.woth_locations:
                    priority_transition_to_helm = hint_candidate_entrances[0]
                    continue
                # If this map has only one entrance, it's an isolated entrance that would be among the most helpful to hint
                if len(hint_candidate_entrances) == 1:
                    isolated_interesting_transitions.append([hint_candidate_entrances[0], woth_location_id])
                # Every map has at least one entrance (or else you couldn't get to it, duh)
                # If there are no relevant entrances, it's probably a region accessed by unshuffled entrances (e.g. Chunky Minecart in coupled)
                elif len(hint_candidate_entrances) != 0:
                    # For connectors, pick the entrance that the playthrough finds first
                    for transition_id in spoiler.playthroughTransitionOrder:
                        if transition_id in hint_candidate_entrances:
                            isolated_interesting_transitions.append([transition_id, woth_location_id])
                            break
            spoiler.settings.random.shuffle(isolated_interesting_transitions)
            # If Helm access must be prioritized, force it to be hinted first
            if priority_transition_to_helm is not None:
                isolated_interesting_transitions.insert(0, [priority_transition_to_helm, Locations.HelmKey])
            # If there are more entrance hints planned than interesting transitions to hint, we're out of space for entrance hints
            if len(isolated_interesting_transitions) < hintset.expectedDistribution[HintType.EntranceV2]:
                diff = hintset.expectedDistribution[HintType.EntranceV2] - len(isolated_interesting_transitions)
                hintset.expectedDistribution[HintType.EntranceV2] -= diff
                # Run through the distribution looking for the next best available hint type to use
                if HintType.WothLocation in hintset.expectedDistribution:
                    hintset.expectedDistribution[HintType.WothLocation] += diff
                elif HintType.RegionItemCount in hintset.expectedDistribution:
                    hintset.expectedDistribution[HintType.RegionItemCount] += diff
                elif HintType.FoolishRegion in hintset.expectedDistribution:
                    hintset.expectedDistribution[HintType.FoolishRegion] += diff
                else:
                    hintset.expectedDistribution[HintType.Joke] += diff
            for i in range(hintset.expectedDistribution[HintType.EntranceV2]):
                pair_to_hint = isolated_interesting_transitions[i]
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                entranceName = ShufflableExits[pair_to_hint[0]].name
                message = f"Entering \x08{entranceName}\x08 should be of great interest to your quest."
                hint_location.hint_type = HintType.EntranceV2
                hint_location.related_location = pair_to_hint[1]
                hintset.globally_hinted_location_ids.append(pair_to_hint[1])
                UpdateHint(hint_location, message)

        # WotH Location hints list a location that is Way of the Hoard. Most applicable in item rando.
        if HintType.WothLocation in hintset.expectedDistribution and hintset.expectedDistribution[HintType.WothLocation] > 0:
            hintable_location_ids = []
            for location_id in spoiler.woth_locations:
                location = spoiler.LocationList[location_id]
                # Only hint things that are in shuffled locations - don't hint starting moves because you can't know which move it refers to and don't hint the Helm Key if you know key 8 is there
                if (
                    location.type in spoiler.settings.shuffled_location_types
                    and location.type not in (Types.TrainingBarrel, Types.PreGivenMove, Types.Climbing, Types.Cannons)
                    and not (spoiler.settings.key_8_helm and location_id == Locations.HelmKey)
                ):
                    # WotH Keys that are in Shops and have nothing else on the path to them will already be entirely covered and solved with the guaranteed multipath hint
                    if ItemList[location.item].type == Types.Key and location.type == Types.Shop and location_id in spoiler.woth_paths.keys() and len(spoiler.woth_paths[location_id]) == 1:
                        continue
                    hintable_location_ids.append(location_id)
            spoiler.settings.random.shuffle(hintable_location_ids)
            placed_woth_hints = 0
            while placed_woth_hints < hintset.expectedDistribution[HintType.WothLocation]:
                # If you run out of hintable woth locations, throw in a foolish for their troubles - this should only happen if there's very few late woth locations.
                if len(hintable_location_ids) == 0:
                    hintset.expectedDistribution[HintType.WothLocation] -= 1
                    if HintType.FoolishRegion in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.FoolishRegion] += 1
                    elif HintType.RegionItemCount in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.RegionItemCount] += 1
                    else:
                        hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                hinted_loc_id = None
                # Use our last WotH hint to hint the currently most unhinted location
                if hintset.expectedDistribution[HintType.WothLocation] - placed_woth_hints == 1:
                    hintset.CalculateHintScores(spoiler, multipath_dict_goals)
                    if any(hintset.wothLocationUnhintedScores.keys()):
                        # Sort the locations by unhinted score from the scored hintset
                        sorted_unhinted_locs = sorted(hintset.wothLocationUnhintedScores.items(), key=lambda x: x[1], reverse=True)
                        while hinted_loc_id is None and any(sorted_unhinted_locs):
                            candidate_loc_id = sorted_unhinted_locs.pop(0)[0]
                            # If the top candidate is hintable, we're done here
                            if candidate_loc_id in hintable_location_ids:
                                hinted_loc_id = candidate_loc_id
                if hinted_loc_id is None:
                    hinted_loc_id = spoiler.settings.random.choice(hintable_location_ids)
                # Soft reroll duplicate hints based on hint reroll parameters
                rerolls = 0
                while rerolls < hint_reroll_cap and hinted_loc_id in hintset.globally_hinted_location_ids and spoiler.settings.random.random() <= hint_reroll_chance:
                    hinted_loc_id = spoiler.settings.random.choice(hintable_location_ids)
                    rerolls += 1
                # After this point, the hinted_loc_id is locked in and cannot be changed!

                hintset.globally_hinted_location_ids.append(hinted_loc_id)
                hintable_location_ids.remove(hinted_loc_id)
                # Attempt to find a door that will be accessible before the location is
                hint_options = hintset.getHintLocationsForAccessibleHintItems(spoiler.accessible_hints_for_location[hinted_loc_id])
                if len(hint_options) > 0:
                    hint_location = spoiler.settings.random.choice(hint_options)
                # If there are no doors available, it's likely a very early woth location. Go find a better location to hint.
                else:
                    continue
                hint_color = level_colors[spoiler.LocationList[hinted_loc_id].level]
                message = f"{hint_color}{spoiler.LocationList[hinted_loc_id].name}{hint_color} is on the \x04Way of the Hoard\x04."
                hint_location.related_location = hinted_loc_id
                hint_location.hint_type = HintType.WothLocation
                UpdateHint(hint_location, message)
                placed_woth_hints += 1
                if placed_woth_hints == hintset.expectedDistribution[HintType.WothLocation]:
                    hint_location.is_last_woth_hint = True

        # Seeking hints are upgraded Scouring hints that only tell you about regions containing a WotH vial.
        # These are functionally the same as WotH hints under the hood, so nearly all the logic remains the same.
        if HintType.Seeking in hintset.expectedDistribution and hintset.expectedDistribution[HintType.Seeking] > 0:
            hintable_location_ids = []
            hintable_regions_by_location = {}
            for location_id in spoiler.woth_locations:
                location = spoiler.LocationList[location_id]
                # Only hint things that are in shuffled locations - don't hint starting moves because you can't know which move it refers to and don't hint the Helm Key if you know key 8 is there
                if (
                    location.type in spoiler.settings.shuffled_location_types
                    and location.type not in (Types.TrainingBarrel, Types.PreGivenMove, Types.Climbing, Types.Cannons)
                    and not (spoiler.settings.key_8_helm and location_id == Locations.HelmKey)
                ):
                    # Two key differences: no shop locations, we're only concerned with Vial items here
                    location = spoiler.LocationList[location_id]
                    if location.type == Types.Shop or ItemList[location.item].type not in (Types.Shop, Types.TrainingBarrel, Types.Shockwave, Types.Climbing, Types.Cannons):
                        continue
                    hintable_location_ids.append(location_id)
                    hintable_regions_by_location[location_id] = GetRegionIdOfLocation(spoiler, location_id)
            spoiler.settings.random.shuffle(hintable_location_ids)
            placed_woth_hints = 0
            while placed_woth_hints < hintset.expectedDistribution[HintType.Seeking]:
                # If you run out of hintable woth locations, throw in a foolish for their troubles - this should only happen if there's very few late woth locations.
                if len(hintable_location_ids) == 0:
                    hintset.expectedDistribution[HintType.Seeking] -= 1
                    if HintType.FoolishRegion in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.FoolishRegion] += 1
                    elif HintType.RegionItemCount in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.RegionItemCount] += 1
                    else:
                        hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                hinted_loc_id = None
                # Use our last *seeking* hint to hint the currently most unhinted location
                if hintset.expectedDistribution[HintType.WothLocation] - placed_woth_hints == 1:
                    hintset.CalculateHintScores(spoiler, multipath_dict_goals)
                    if any(hintset.wothLocationUnhintedScores.keys()):
                        # Sort the locations by unhinted score from the scored hintset
                        sorted_unhinted_locs = sorted(hintset.wothLocationUnhintedScores.items(), key=lambda x: x[1], reverse=True)
                        while hinted_loc_id is None and any(sorted_unhinted_locs):
                            candidate_loc_id = sorted_unhinted_locs.pop(0)[0]
                            # If the top candidate is hintable, we're done here
                            if candidate_loc_id in hintable_location_ids:
                                hinted_loc_id = candidate_loc_id
                if hinted_loc_id is None:
                    hinted_loc_id = spoiler.settings.random.choice(hintable_location_ids)
                # Soft reroll duplicate hints based on hint reroll parameters
                rerolls = 0
                while rerolls < hint_reroll_cap and hinted_loc_id in hintset.globally_hinted_location_ids and spoiler.settings.random.random() <= hint_reroll_chance:
                    hinted_loc_id = spoiler.settings.random.choice(hintable_location_ids)
                    rerolls += 1
                # After this point, the hinted_loc_id is locked in and cannot be changed!

                region = spoiler.RegionList[hintable_regions_by_location[hinted_loc_id]]
                hintset.hinted_region_names.append(region.hint_name)
                hintset.globally_hinted_location_ids.append(hinted_loc_id)
                hintable_location_ids.remove(hinted_loc_id)
                # Also remove any other location that shares this region so as to not scour hint the same region twice
                for loc_id, region_id in hintable_regions_by_location.items():
                    if region_id == hintable_regions_by_location[hinted_loc_id] and loc_id in hintable_location_ids:
                        # This could lead to trouble if multiple items in the same region are WotH, but you know what they say: clear your hinted regions, eh?
                        hintable_location_ids.remove(loc_id)

                # Attempt to find a door that will be accessible before the location is
                hint_options = hintset.getHintLocationsForAccessibleHintItems(spoiler.accessible_hints_for_location[hinted_loc_id])
                if len(hint_options) > 0:
                    hint_location = spoiler.settings.random.choice(hint_options)
                # If there are no doors available, it's likely a very early woth location. Go find a better location to hint.
                else:
                    continue

                # We guarantee there's a potion in this region by filtering down to Potion WotH locations earlier
                region_potion_data = spoiler.region_hintable_count[region.hint_name]["Potion"]

                hint_color = level_colors[spoiler.LocationList[hinted_loc_id].level]
                plural = "s" if region_potion_data["count"] > 1 else ""
                lies = "lie" if plural else "lies"
                article = "a" if plural else "the"
                message = f"There {lies} {region_potion_data["count"]} vial{plural} in the {hint_color}{HINT_REGION_PAIRING.get(region.hint_name, region.hint_name.name)}{hint_color}. Seeking out {article} vial there should prove useful."
                hint_location.related_location = hinted_loc_id
                hint_location.hint_type = HintType.WothLocation
                UpdateHint(hint_location, message)
                placed_woth_hints += 1
                if placed_woth_hints == hintset.expectedDistribution[HintType.WothLocation]:
                    hint_location.is_last_woth_hint = True

        # Foolish Region hints state that a hint region is foolish. Useful in item rando.
        # Foolish regions contain no major items that would block any amount of progression, even non-required progression
        if HintType.FoolishRegion in hintset.expectedDistribution and hintset.expectedDistribution[HintType.FoolishRegion] > 0:
            # Determine how many locations are contained in the foolish regions
            total_foolish_location_score = 0
            foolish_region_location_score = {}
            for foolish_name in spoiler.foolish_region_names:
                foolish_location_score = 0
                shops_in_region = 0
                regions_in_region = [region for region in spoiler.RegionList.values() if region.hint_name == foolish_name]
                for region in regions_in_region:
                    foolish_location_score += len(
                        [
                            loc
                            for loc in region.locations
                            if not spoiler.LocationList[loc.id].inaccessible
                            and spoiler.LocationList[loc.id].type in spoiler.settings.shuffled_location_types
                            and not spoiler.LocationList[loc.id].constant
                        ]
                    )
                    if region.level == Levels.Shops and region.hint_name != HintRegion.Jetpac:  # Jetpac isn't a "real" shop, it's in the Shops level for convenience
                        shops_in_region += 1
                # "Medal Rewards" regions are cb foolish hints, which are just generally more valuable to hint foolish (so long as medals are relevant)
                if foolish_name in MEDAL_REWARD_REGIONS and Types.Medal in spoiler.settings.shuffled_location_types:
                    foolish_location_score += 3
                elif shops_in_region > 0:  # Shops are generally useless foolish locations, so don't bother
                    continue
                foolish_location_score = foolish_location_score**1.25  # Exponentiation of this score puts additional emphasis (but not too much) on larger regions
                total_foolish_location_score += foolish_location_score
                foolish_region_location_score[foolish_name] = foolish_location_score
            spoiler.settings.random.shuffle(spoiler.foolish_region_names)
            for i in range(hintset.expectedDistribution[HintType.FoolishRegion]):
                # If you run out of foolish regions (maybe in an all medals run?)
                if len(foolish_region_location_score.keys()) == 0 or sum(foolish_region_location_score.values()) == 0:  # You can either expend the whole list or run out of eligible regions
                    # Replace remaining move hints with region item count hints, because it sounds like you need em
                    hintset.expectedDistribution[HintType.FoolishRegion] -= 1
                    if HintType.RegionItemCount in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.RegionItemCount] += 1
                    # ...unless you don't have them. Good one! Probably should revisit this later cause I can smell the torches being lit
                    else:
                        hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                hinted_region_name = spoiler.settings.random.choices(list(foolish_region_location_score.keys()), foolish_region_location_score.values())[
                    0
                ]  # Weighted random choice from list of foolish region names
                del foolish_region_location_score[hinted_region_name]
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                level_color = "\x05"
                level = Levels.DKIsles
                for region_id in Regions:
                    if spoiler.RegionList[region_id].hint_name == hinted_region_name:
                        region_level = spoiler.RegionList[region_id].level
                        level_color = level_colors[region_level]
                        break
                if hinted_region_name in MEDAL_REWARD_REGIONS:
                    message = f"It would be \x05foolish\x05 to collect {level_color}{short_level_list[region_level]} Colored Bananas{level_color}."
                else:
                    message = f"It would be \x05foolish\x05 to explore the {level_color}{HINT_REGION_PAIRING.get(hinted_region_name, hinted_region_name.name)}{level_color}."
                hint_location.hint_type = HintType.FoolishRegion
                UpdateHint(hint_location, message)

        # Pathless hints are the evolution of foolish moves - it hints a move that is not on the path to anything else.
        # You may use a pathless move as a part of an either/or, but it will not be strictly required for anything.
        # Slams are banned from being hinted this way cause I do not want to deal with that *at all*
        # Hints are weighted towards more impactful things: guns, instruments, and good training moves.
        # Experts only! This demands you understand what *precisely* pathless means to avoid pitfalls of conflicting hints.
        if HintType.ForeseenPathless in hintset.expectedDistribution and hintset.expectedDistribution[HintType.ForeseenPathless] > 0:
            pathless_move_score = {}
            for move in spoiler.pathless_moves:
                # Some moves are just better than others - these are less likely to not be on paths, and it's really good to know that.
                if move in [
                    Items.Coconut,  # All the guns
                    Items.Peanut,
                    Items.Grape,
                    Items.Feather,
                    Items.Pineapple,
                    Items.Bongos,  # All the instruments
                    Items.Guitar,
                    Items.Trombone,
                    Items.Saxophone,
                    Items.Triangle,
                    Items.Barrels,  # All the good training moves
                    Items.Vines,
                    Items.Climbing,
                    Items.Cannons,
                    Items.Swim,
                    Items.Camera,  # Camera and Shockwave
                    Items.Shockwave,
                    Items.CameraAndShockwave,
                    Items.RocketbarrelBoost,  # A few extra moves that are particularly useful
                    Items.MiniMonkey,
                    Items.PrimatePunch,
                ]:
                    pathless_move_score[move] = 4  # These moves are four times as likely as any other move to get picked now
                else:
                    pathless_move_score[move] = 1
            for i in range(hintset.expectedDistribution[HintType.ForeseenPathless]):
                # If somehow you end up with more hints than there are pathless moves...
                if len(pathless_move_score.keys()) <= 0:
                    # Convert to region item count hints because it sounds like you need em
                    hintset.expectedDistribution[HintType.ForeseenPathless] -= 1
                    if HintType.RegionItemCount in hintset.expectedDistribution:
                        hintset.expectedDistribution[HintType.RegionItemCount] += 1
                    # ...unless you don't have em. Another one to revisit later.
                    else:
                        hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                pathless_item = spoiler.settings.random.choices(list(pathless_move_score.keys()), pathless_move_score.values())[0]
                del pathless_move_score[pathless_item]
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                message = f"I have foreseen that there are \x0bno paths to the Hoard\x0b which contain \x04{ItemList[pathless_item].name}\x04."
                hint_location.hint_type = HintType.ForeseenPathless
                UpdateHint(hint_location, message)

        # Region Item Count hints tell you how many potions are in contained in the entirety of a hint region.
        # Currently it randomly picks a region that has a non-zero amount of potions in it, but it cannot hint shop regions.
        if HintType.RegionItemCount in hintset.expectedDistribution and hintset.expectedDistribution[HintType.RegionItemCount] > 0:
            hintable_region_names = list(spoiler.region_hintable_count.keys())
            hintable_region_names = [r for r in hintable_region_names if r not in hintset.hinted_region_names]
            spoiler.settings.random.shuffle(hintable_region_names)
            for i in range(hintset.expectedDistribution[HintType.RegionItemCount]):
                # If somehow you end up with more hints than there are regions with moves in them...
                if len(hintable_region_names) <= 0:
                    # You made some meme of a seed so have some meme hints
                    hintset.expectedDistribution[HintType.RegionItemCount] -= 1
                    hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                region_name_to_hint = None

                # Try to find a scouring-hintable region that actually contains useful info
                valid_region_found = False
                hintset.CalculateHintScores(spoiler, multipath_dict_goals)
                # If we still have ugly unhinted locations, we should prioritize hinting those where possible
                if any(hintset.wothLocationUnhintedScores.keys()):
                    # Sort the locations by unhinted score from the scored hintset
                    sorted_unhinted_locs = sorted(hintset.wothLocationUnhintedScores.items(), key=lambda x: x[1], reverse=True)
                    # Find the first location in the sorted list that is in a region we can hint
                    while region_name_to_hint is None and any(sorted_unhinted_locs):
                        # If no score is over 0.8, there's no point in using this system, just get a random one
                        if not any(score > 0.8 for score in hintset.wothLocationUnhintedScores.values()):
                            break
                        candidate_loc = sorted_unhinted_locs.pop(0)[0]
                        # The unhinted item in question must be a vial for this hint to make any sense
                        if ItemList[spoiler.LocationList[candidate_loc].item].type in (Types.Shop, Types.TrainingBarrel, Types.Shockwave, Types.Climbing, Types.Cannons):
                            candidate_region_name = spoiler.RegionList[GetRegionIdOfLocation(spoiler, candidate_loc)].hint_name
                            # Ensure this region is in a hintable one (i.e. not a shop region) and that we haven't hinted this region already
                            if candidate_region_name in hintable_region_names:
                                region_name_to_hint = candidate_region_name
                                hintable_region_names.remove(candidate_region_name)
                                valid_region_found = True
                # If we're not leveraging the score, we need to at least ensure the region has useful info
                while not valid_region_found:
                    # If we somehow run out, eject - we'll handle that case shortly (RARE)
                    if len(hintable_region_names) == 0:
                        break
                    # Start with a random one
                    region_name_to_hint = hintable_region_names.pop()
                    # If the region's hintable items are only in unshuffled locations, it's not an interesting hint
                    # Crucially, unshuffled locations still contribute to the count so as to not make the hints lie
                    for region_item in spoiler.region_hintable_count[region_name_to_hint].keys():
                        region_item_data = spoiler.region_hintable_count[region_name_to_hint][region_item]
                        if any(region_item_data["shuffled_locations"]):
                            valid_region_found = True
                            break
                if not valid_region_found:
                    # If you managed to attempt to make a scouring hint with some bizarre setup such that the only regions
                    # that contain interesting items are unshuffled, what the heck man.
                    # You made some meme of a seed so have some meme hints. How dare you make me account for this, shame on you.
                    hintset.expectedDistribution[HintType.RegionItemCount] -= 1
                    hintset.expectedDistribution[HintType.Joke] += 1
                    continue
                hintset.hinted_region_names.append(region_name_to_hint)
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                level_color = "\x05"
                for region_id in Regions:
                    if spoiler.RegionList[region_id].hint_name == region_name_to_hint:
                        level_color = level_colors[spoiler.RegionList[region_id].level]
                        break
                region_items = list(spoiler.region_hintable_count[region_name_to_hint].keys())
                max_item_name = None
                max_plural = None
                max_count = -1
                for region_item in region_items:
                    region_item_data = spoiler.region_hintable_count[region_name_to_hint][region_item]
                    count = region_item_data["count"]
                    if count > max_count and len(region_item_data["shuffled_locations"]) > 0:
                        # Find the item in the region with the most *stuff*. This is the most valuable
                        max_count = count
                        max_plural = region_item_data["plural"]
                        max_item_name = region_item
                displayed_item_name = max_plural if max_count > 1 else max_item_name
                message = f"Scouring the {level_color}{HINT_REGION_PAIRING.get(region_name_to_hint, region_name_to_hint.name)}{level_color} will yield you \x0d{max_count} {displayed_item_name}\x0d."
                hint_location.hint_type = HintType.RegionItemCount
                hint_location.related_hint_region_id = region_name_to_hint
                UpdateHint(hint_location, message)

        # If any Helm doors are random, place a hint for each random door somewhere
        if HintType.RequiredHelmDoorHint in hintset.expectedDistribution and hintset.expectedDistribution[HintType.RequiredHelmDoorHint] > 0:
            placed_requiredhelmdoorhints = 0
            helmdoor_vars = {
                BarrierItems.GoldenBanana: "Golden Banana",
                BarrierItems.Blueprint: "Blueprint",
                BarrierItems.CompanyCoin: "Special Coin",
                BarrierItems.Key: "Key",
                BarrierItems.Medal: "Medal",
                BarrierItems.Crown: "Crown",
                BarrierItems.Fairy: "Fairy",
                BarrierItems.RainbowCoin: "Rainbow Coin",
                BarrierItems.Bean: "Bean",
                BarrierItems.Pearl: "Pearl",
            }
            if spoiler.settings.crown_door_random:
                item_name = helmdoor_vars[spoiler.settings.crown_door_item]
                if spoiler.settings.crown_door_item_count > 1:
                    if spoiler.settings.crown_door_item == BarrierItems.Fairy:
                        item_name = "Fairies"  # English is so rude sometimes
                    else:
                        item_name = item_name + "s"
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                message = f"There lies a \x05gate in Hideout Helm\x05 that requires \x04{spoiler.settings.crown_door_item_count} {item_name}\x04."
                hint_location.hint_type = HintType.RequiredHelmDoorHint
                UpdateHint(hint_location, message)
                placed_requiredhelmdoorhints += 1
            if spoiler.settings.coin_door_random and placed_requiredhelmdoorhints < hintset.expectedDistribution[HintType.RequiredHelmDoorHint]:
                item_name = helmdoor_vars[spoiler.settings.coin_door_item]
                if spoiler.settings.coin_door_item_count > 1:
                    if spoiler.settings.coin_door_item == BarrierItems.Fairy:
                        item_name = "Fairies"  # Plurals? Consistency? A pipe dream
                    else:
                        item_name = item_name + "s"
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                message = f"There lies a \x05gate in Hideout Helm\x05 that requires \x04{spoiler.settings.coin_door_item_count} {item_name}\x04."
                hint_location.hint_type = HintType.RequiredHelmDoorHint
                UpdateHint(hint_location, message)

        # At least one Helm Order hint should be placed, but they can be placed randomly. If the player needs the info, they can seek it out.
        if HintType.HelmOrder in hintset.expectedDistribution:
            for i in range(hintset.expectedDistribution[HintType.HelmOrder]):
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                default_order = [Kongs.donkey, Kongs.chunky, Kongs.tiny, Kongs.lanky, Kongs.diddy]
                helm_order = [default_order[room] for room in spoiler.settings.helm_order]
                kong_helm_order = [kong_list[x] for x in helm_order]
                kong_helm_text = ", then ".join(kong_helm_order)
                associated_hint = f"The \x05Blast-O-Matic\x05 can be disabled by using {kong_helm_text}."
                hint_location.hint_type = HintType.HelmOrder
                UpdateHint(hint_location, associated_hint)

        # No need to do anything fancy here - there's often already a K. Rool hint on the player's path (the wall in Helm)
        if HintType.KRoolOrder in hintset.expectedDistribution:
            for i in range(hintset.expectedDistribution[HintType.KRoolOrder]):
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                kong_krool_order = [boss_colors[map_id] + boss_names[map_id] + boss_colors[map_id] for map_id in spoiler.settings.krool_order]
                kong_krool_text = ", then ".join(kong_krool_order)
                associated_hint = f"\x08The final battle\x08 will be against {kong_krool_text}."
                hint_location.hint_type = HintType.KRoolOrder
                UpdateHint(hint_location, associated_hint)

        # Finally, place our joke hints
        if HintType.Joke in hintset.expectedDistribution:
            for i in range(hintset.expectedDistribution[HintType.Joke]):
                hint_location = hintset.getRandomHintLocation(random=spoiler.settings.random)
                if i > 4:
                    message = "What do you think I am, a comedian? Try again in another seed."
                else:
                    jokes = joke_hint_list.copy()
                    spoiler.settings.random.shuffle(jokes)
                    message = jokes.pop()
                # Way of the Bean joke hint - yes, this IS worth it
                if message == "[[WOTB]]":
                    bean_location_id = None
                    for id, location in spoiler.LocationList.items():
                        if location.item == Items.Bean:
                            bean_location_id = id
                    # If we didn't find the bean, just get another joke hint :(
                    if bean_location_id is None:
                        message = jokes.pop()
                    else:
                        bean_region = spoiler.RegionList[GetRegionIdOfLocation(spoiler, bean_location_id)]
                        hinted_location_text = bean_region.getHintRegionName()
                        message = f"The Way of the Bean concludes in the {hinted_location_text}."
                        hint_location.related_location = bean_location_id
                hint_location.hint_type = HintType.Joke
                UpdateHint(hint_location, message)

        # Evaluate the scoring
        # If it appears too hard, make better hints more prevalent by adjusting weights, weaker hints less prevalent and start over
        # - How hard is too hard? Could this be a setting? *Should* this be a setting? Certainly nothing more abstract than "easy/med/hard"
        hintset.CalculateHintScores(spoiler, multipath_dict_goals)
        if best_hintset is None or hintset.unhintedScore < best_hintset.unhintedScore:
            best_hintset = hintset
        if hintset.unhintedScore < 2.0:
            hintset_success = True
        else:
            filler_hint_weights = CalibrateHintWeights(filler_hint_weights)
        # print("Compiled a " + str(hintset.unhintedScore) + " score")

    # After the loop, best_hintset is what we use as the hintset for the seed
    spoiler.unhinted_score = best_hintset.unhintedScore
    spoiler.poor_scoring_locations = {}
    for loc_id, score in best_hintset.worstHintedLocations.items():
        location = spoiler.LocationList[loc_id]
        spoiler.poor_scoring_locations[location.name + " (" + ItemList[location.item].name + ")"] = score

    # Dim hints - these are only useful (and doable) if item rando is on
    if spoiler.settings.dim_solved_hints and spoiler.settings.shuffle_items:
        AssociateHintsWithFlags(spoiler, best_hintset)

    spoiler.hintset = best_hintset
    return True


def CalculateUselessLocations(spoiler: Spoiler):
    """Determine which locations are particularly useless to hint based on the settings."""
    useless_locations = {
        Items.Bean: [],
        Items.HideoutHelmKey: [],
        Maps.KroolDonkeyPhase: [],
        Maps.KroolDiddyPhase: [],
        Maps.KroolLankyPhase: [],
        Maps.KroolTinyPhase: [],
        Maps.KroolChunkyPhase: [],
    }
    # Your training in Gorilla Gone, Monkeyport, Climbing and Vines are always pointless hints if Key 8 is in Helm, so let's not
    if spoiler.settings.key_8_helm and Locations.HelmKey in spoiler.woth_paths.keys():
        useless_moves = []
        if spoiler.settings.activate_all_bananaports != ActivateAllBananaports.isles_inc_helm_lobby:
            useless_moves.append(Items.Vines)
        if not spoiler.settings.switchsanity_enabled:
            useless_moves.append(Items.Monkeyport)
        if not spoiler.settings.switchsanity_enabled and spoiler.settings.activate_all_bananaports != ActivateAllBananaports.isles_inc_helm_lobby:
            useless_moves.append(Items.GorillaGone)
        useless_locations[Items.HideoutHelmKey] = [
            loc for loc in spoiler.woth_paths[Locations.HelmKey] if (loc in TrainingBarrelLocations or loc in PreGivenLocations) and spoiler.LocationList[loc].item in useless_moves
        ]
        useless_locations[Items.HideoutHelmKey].append(Locations.HelmKey)  # Also don't count the known location of the key itself
    # Your training in moves which you know are always needed beat the final battle are pointless to hint
    dk_phase_requirement = [Items.Climbing]
    chunky_phase_requirement = [Items.PrimatePunch, Items.HunkyChunky, Items.GorillaGone]
    if spoiler.settings.cannons_require_blast:
        dk_phase_requirement.append(Items.BaboonBlast)
    if spoiler.settings.chunky_phase_slam_req_internal != SlamRequirement.green:
        chunky_phase_requirement.append(Items.ProgressiveSlam)
    required_moves = {
        Maps.JapesBoss: [Items.Barrels],
        Maps.AztecBoss: [Items.Barrels],
        Maps.FactoryBoss: [Items.PonyTailTwirl],
        Maps.GalleonBoss: [],
        Maps.FungiBoss: [Items.Barrels, Items.HunkyChunky],
        Maps.CavesBoss: [Items.Barrels],
        Maps.CastleBoss: [],
        Maps.KroolDonkeyPhase: dk_phase_requirement,
        Maps.KroolDiddyPhase: [Items.Peanut, Items.RocketbarrelBoost],
        Maps.KroolLankyPhase: [Items.Barrels, Items.Trombone],
        Maps.KroolTinyPhase: [Items.Feather, Items.MiniMonkey],
        Maps.KroolChunkyPhase: chunky_phase_requirement,
    }
    # If the Bean isn't shuffled, hinting the Bean location is pointless
    if (
        spoiler.settings.win_condition_item == WinConditionComplex.req_bean
        and ItemRandoListSelected.bean not in spoiler.settings.item_rando_list_selected
        and Locations.ForestBean in spoiler.woth_paths.keys()
    ):
        useless_locations[Items.Bean] = [Locations.ForestBean]
    if IsDDMSSelected(spoiler.settings.hard_bosses_selected, HardBossesSelected.beta_lanky_phase):
        required_moves[Maps.KroolLankyPhase] = [Items.Barrels, Items.Grape]
    for map_id in required_moves:
        if map_id in spoiler.settings.krool_order and map_id in spoiler.krool_paths.keys():
            useless_locations[map_id] = [
                loc for loc in spoiler.krool_paths[map_id] if (loc in TrainingBarrelLocations or loc in PreGivenLocations) and spoiler.LocationList[loc].item in required_moves[map_id]
            ]
    return useless_locations


def CalibrateHintWeights(filler_hint_weights):
    """Strengthen the hint weights by making the large numbers larger and small numbers smaller."""
    # Filler hint default weights are based on how strong the hints are relative to other filler weights.
    # To strengthen them, we simply need to make large ones relative to others a little bit larger (~10%) and lower the smaller ones (-10%)
    for hint_type in filler_hint_weights:
        if filler_hint_weights[hint_type] >= 1.0:
            filler_hint_weights[hint_type] *= 1.1
        else:
            filler_hint_weights[hint_type] *= 0.9
    return filler_hint_weights
