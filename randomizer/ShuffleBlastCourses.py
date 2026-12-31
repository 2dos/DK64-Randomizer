from enum import IntEnum, auto
import math

class BlastCourseEnd(IntEnum):
    item = auto()
    star = auto()
    bonus = auto()

class BlastCannonMovementType(IntEnum):
    up_down = 0
    left_right = 1
    full_h_rotation = 2
    auto_fire = 3
    up_down_lower_damping = 4

HVEL_INIT = 700
YVEL_INIT = 0
YACC = -20
HACC = -1
YACC_ACTIVATION = 680
DISTANCE_RATIO = 0.025

def simulateBlastShot(start: tuple, endpoint: tuple, target_dist: float, exclusion_zones: list = None) -> tuple:
    """Get the coordinates after target_dist of travel horizontally."""
    dx = endpoint[0] - start[0]
    dz = endpoint[2] - start[2]
    dist = math.sqrt((dx * dx) + (dz * dz))
    y = start[1]
    hvel = HVEL_INIT
    yvel = YVEL_INIT
    dist_travelled = 0
    while target_dist > 0:
        target_dist -= (hvel * DISTANCE_RATIO)
        dist_travelled += (hvel * DISTANCE_RATIO)
        x = start[0] + ((dist_travelled / dist) * dx)
        z = start[2] + ((dist_travelled / dist) * dz)
        y += (yvel * DISTANCE_RATIO)
        if exclusion_zones is not None:
            for zn in exclusion_zones:
                if zn.isInZone(x, y, z):
                    return None
        if hvel < YACC_ACTIVATION:
            yvel += YACC
        hvel += HACC
    end_x = start[0] + ((dist_travelled / dist) * dx)
    end_z = start[2] + ((dist_travelled / dist) * dz)
    return (end_x, y, end_z)

def getMidpoint(start: tuple, endpoint: tuple, is_target: bool, ratio: float = 0.5) -> tuple:
    """
        Calculate the midpoint between two cannons.
        If is_target is true, then the y position will be at the start coords
        y position acting as a 'target' to aim for rather than something you need to touch.
    """
    dx = endpoint[0] - start[0]
    dz = endpoint[2] - start[2]
    dist = math.sqrt((dx * dx) + (dz * dz))
    targ_dist = ratio * dist
    output = list(simulateBlastShot(start, endpoint, targ_dist))
    if is_target:
        output[1] = start[1]
    return tuple(output)

def calculateOutputY(start_coords: tuple, endpoint_x: int, endpoint_z: int, exclusion_zones: list = None):
    """Calculate the output Y position based on the gravity."""
    dx = endpoint_x - start_coords[0]
    dz = endpoint_z - start_coords[2]
    dist = math.sqrt((dx * dx) + (dz * dz))
    output = simulateBlastShot(start_coords, (endpoint_x, 0, endpoint_z), dist, exclusion_zones)
    if output is None:
        return None
    return output[1]

y_capped_rotations = (
    BlastCannonMovementType.left_right,
    BlastCannonMovementType.full_h_rotation,
    BlastCannonMovementType.auto_fire,
)

def selectRandomBarrelPattern(rand) -> dict:
    """Choose a random series of parameters for the previous barrel to operate under."""
    movement_types = [
        BlastCannonMovementType.up_down,
        BlastCannonMovementType.left_right,
        BlastCannonMovementType.full_h_rotation,
        BlastCannonMovementType.auto_fire,
        BlastCannonMovementType.up_down_lower_damping,
    ]
    # 124 struct:
    #
    # s32 unk4 - distance cap
    # - 
    # s32 unk8 - rotation type
    #
    #
    rotation = rand.choice(movement_types)
    output = {
        "rotation": rotation
    }
    return output

class BlastCourseZone:
    """Class to store information about a blast course zone."""

    def __init__(self, x_bounds: tuple, y_bounds: tuple, z_bounds: tuple, radius: float = None):
        """Initialize with given parameters."""
        self.min_x = min(list(x_bounds))
        self.max_x = max(list(x_bounds))
        self.min_y = min(list(y_bounds))
        self.max_y = max(list(y_bounds))
        self.min_z = min(list(z_bounds))
        self.max_z = max(list(z_bounds))
        self.radius = radius

    def isInZone(self, x: float, y: float, z: float):
        for x_check in (x - 10, x + 10, 10):
            for y_check in (y - 10, y + 10, 10):
                for z_check in (z - 10, z + 10, 10):
                    if radius is None:
                        if zn.min_x > x_check or x_check > zn.max_x:
                            continue
                        if zn.min_y > y_check or y_check > zn.max_y:
                            continue
                        if zn.min_z > z_check or z_check > zn.max_z:
                            continue
                        return True
                    else:
                        dx = x_check - zn.min_x
                        dy = y_check - zn.min_y
                        dz = z_check - zn.min_y
                        if ((dx * dx) + (dy * dy) + (dz * dz)) < (radius * radius):
                            return True

        return False

    def pickRandomSolo(self, rand, exclusion_zones: list[BlastCourseZone], previous_point: dict, distance_cap: int) -> tuple:
        """Pick a random location, return None if invalid."""
        while True:
            x = rand.randint(self.min_x, self.max_x)
            max_y = self.max_y
            if previous_point is not None:
                if previous_point["rotation"] in y_capped_rotations:
                    max_y = previous_point["coords"][1]
            z = rand.randint(self.min_z, self.max_z)
            if previous_point is None:
                break
            prev_coords = previous_point["coords"]
            dx = x - prev_coords[0]
            dz = z - prev_coords[2]
            if ((dx * dx) + (dz * dz)) < (distance_cap * distance_cap):
                break
        y = rand.randint(self.min_y, self.max_y)
        if previous_point is not None:
            y = calculateOutputY(previous_point["coords"], x, z)
            if y is None:  # Shot hit an exclusion zone
                return None
        for zn in exclusion_zones:
            if zn.isInZone(x, y, z):
                return None
        return (x, y, z)

    def pickRandom(self, rand, exclusion_zones: list[BlastCourseZone], previous_point: dict, distance_cap: int) -> tuple:
        """Pick a random blast cannon spot, with safeguards."""
        for x in range(10):
            point = self.pickRandomSolo(rand, exclusion_zones, previous_point, distance_cap)
            if point is not None:
                return point
        return None
            

class BlastCourseData:
    """Class to store information about a blast course."""

    def __init__(self, encompass_zone: BlastCourseZone, exclusion_zones: list[BlastCourseZone], cannon_count: int, end_target: BlastCourseEnd, end_target_id: int = None, intermediates_count: int = 0, intermediates_obj_id: int = None):
        """Initialize with given parameters."""

        self.encompass_zone = encompass_zone
        self.exclusion_zones = exclusion_zones.copy()
        self.temporary_exclusion_zones = []
        self.cannon_count = cannon_count
        self.end_target = end_target
        self.end_target_id = end_target_id
        self.intermediates_count = intermediates_count
        self.intermediates_obj_id = intermediates_obj_id

    def pushExclusionSphere(self, coords: tuple, radius: float = 100):
        """Push a temporary exclusion sphere based on a coords tuple."""
        self.temporary_exclusion_zones.append(BlastCourseZone((coords[0], coords[0]), (coords[1], coords[1]), (coords[2], coords[2]), radius))

    def determineCourse(self, rand, distance_cap: int = 700) -> dict:
        """Determine the blast course data."""
        while True:
            output = {
                "cannons": [],
                "endpoint": None
            }
            self.temporary_exclusion_zones = []
            coords = self.encompass_zone.pickRandom(rand, self.exclusion_zones + self.temporary_exclusion_zones, None, distance_cap)
            if coords is None:
                break
            self.pushExclusionSphere(coords)
            output["cannons"].append({
                "coords": coords
            })
            patt = selectRandomBarrelPattern(rand)
            for k in patt:
                output["cannons"][-1][k] = patt[k]
            if cannon_count > 1:
                valid = True
                for x in range(1, cannon_count):
                    coords = self.encompass_zone.pickRandom(rand, self.exclusion_zones + self.temporary_exclusion_zones, output["cannons"][-1], distance_cap)
                    if coords is None:
                        valid = False
                        break
                    self.pushExclusionSphere(coords)
                    output["cannons"].append({
                        "coords": coords
                    })
                    patt = selectRandomBarrelPattern(rand)
                    for k in patt:
                        output["cannons"][-1][k] = patt[k]
                if not valid:
                    break
            coords = self.encompass_zone.pickRandom(rand, self.exclusion_zones + self.temporary_exclusion_zones, output["cannons"][-1], distance_cap)
            if coords is None:
                break
            self.pushExclusionSphere(coords)
            output["endpoint"] = coords
            return output


COURSE_DATA = {
    "japes": BlastCourseData()
}

def ShuffleCourses(settings):
    if not settings.blast_course_rando:
        return {}
    output = {}
    for course, data in COURSE_DATA.items():
        output[course] = data.determineCourse(settings.random)
    return output 