var jquery = $;
// Initialize arrays for listeners, progression presets, and random settings presets
const listeners = [];
const progression_presets = [];
const random_settings_presets = [];
let random_settings_settings = {};
const default_trap_weights = {
  "trap_weight_bubble": 3,
  "trap_weight_reverse": 3,
  "trap_weight_slow": 3,
  "trap_weight_disablea": 1,
  "trap_weight_disableb": 1,
  "trap_weight_disablez": 1,
  "trap_weight_disablecu": 1,
  "trap_weight_getout": 1,
  "trap_weight_dry": 2,
  "trap_weight_flip": 2,
  "trap_weight_icefloor": 2,
  "trap_weight_paper": 2,
  "trap_weight_slip": 3,
  "trap_weight_animal": 1,
  "trap_weight_rockfall": 1,
  "trap_weight_disabletag": 2
};
const default_item_counts = {
  "total_gbs": 161,
  "total_medals": 40,
  "total_fairies": 20,
  "total_crowns": 10,
  "total_rainbow_coins": 16,
  "total_pearls": 5,
};

// Determine the correct URL for fetching presets based on the hostname
let base_url;
let branch;
if (location.hostname === "dev.dk64randomizer.com") {
  base_url = "https://api.dk64rando.com/api";
  branch = "dev";
} else if (location.hostname === "dk64randomizer.com") {
  base_url = "https://api.dk64rando.com/api";
  branch = "stable";
} else {
  base_url = `${location.origin}/api`;
  branch = "dev";
}

// Use fetch to get the presets and populate progression_presets and random_settings_presets
$.ajax({
  url: base_url + "/get_presets?return_blank=true" + "&branch=" + branch,
  dataType: "json",
  async: false,
  success: function (data) {
    progression_presets.push({
      name: "-- Select a Preset --",
      description: " ",
    });
    data.forEach((file) => {
      progression_presets.push(file);
    });
  },
});
$.ajax({
  url: "static/presets/weights/weight_files_raw.json",
  dataType: "json",
  async: false,
  success: function (data) {
    data.presets.forEach((file) => {
      random_settings_presets.push(file);
    });
    random_settings_settings = data.settings;
  },
});

$.ajax({
  url: "./static/patches/pointer_addresses.json",
  dataType: "json",
  async: false,
  success: function (data) {
    pointer_addresses = data;
  },
});

$.ajax({
  url: "./static/patches/symbols.json",
  dataType: "json",
  async: false,
  success: function (data) {
    rom_symbols = data;
  },
});

let user_agent = navigator.userAgent;
if (window.location.protocol != "https:") {
  if (location.hostname != "localhost" && location.hostname != "127.0.0.1") {
    location.href = location.href.replace("http://", "https://");
  }
}

// if the domain is not the main domain, hide dev site warnings and features
if (location.hostname == "dk64randomizer.com") {
  document.getElementById("spoiler_warning_1").style.display = "none";
  document.getElementById("spoiler_warning_2").style.background = "";
  document.getElementById("spoiler_warning_3").style.display = "none";
  document.getElementById("spoiler_warning_4").style.display = "none";
}
if (location.hostname != "localhost") {
  document.getElementById("plando_string_section").style.display = "none";
}

function parse_convert_settings_response(request) {
  // Return the /convert_settings JSON body, or throw with the server's error message.
  var body = null;
  try {
    body = JSON.parse(request.responseText);
  } catch (e) {
    body = null;
  }
  if (request.status !== 200 || body === null || body.error) {
    throw new Error((body && body.error) || "The settings server could not be reached.");
  }
  return body;
}

function decrypt_settings_string_enum(settings_string) {
  // fetch the web endpoint /convert_settings_string using ajax syncronously
  var request = $.ajax({
    type: "POST",
    url: base_url + "/convert_settings" + "?branch=" + branch,
    data: JSON.stringify({ settings: settings_string }),
    contentType: "application/json",
    async: false,
  });
  return parse_convert_settings_response(request);
}

function encrypt_settings_string_enum(settings) {
  // fetch the web endpoint /convert_settings_string using ajax syncronously
  var request = $.ajax({
    type: "POST",
    url: base_url + "/convert_settings" + "?branch=" + branch,
    data: JSON.stringify({ settings: JSON.stringify(settings) }),
    contentType: "application/json",
    async: false,
  });
  return parse_convert_settings_response(request)["settings_string"];
}

function decrypt_cosmetics_string_enum(cosmetics_string) {
  // Decode a cosmetics string into form values through /convert_settings.
  var request = $.ajax({
    type: "POST",
    url: base_url + "/convert_settings" + "?branch=" + branch,
    data: JSON.stringify({ settings: cosmetics_string, cosmetics: true }),
    contentType: "application/json",
    async: false,
  });
  return parse_convert_settings_response(request);
}

function encrypt_cosmetics_string_enum(settings) {
  // Encode the cosmetic and music form values as a cosmetics string through /convert_settings.
  var request = $.ajax({
    type: "POST",
    url: base_url + "/convert_settings" + "?branch=" + branch,
    data: JSON.stringify({ settings: JSON.stringify(settings), cosmetics: true }),
    contentType: "application/json",
    async: false,
  });
  return parse_convert_settings_response(request)["settings_string"];
}

async function try_to_load_from_args() {
  /** Get the args from the URL and then load the seed from the server if it exists. */

  let args = window.location.search;
  if (args.startsWith("?")) {
    args = args.substring(1);
  }

  // Split arguments by "&"
  let argsArray = args.includes("&") ? args.split("&") : [args];
  let argsDict = {};

  // Populate argsDict with key-value pairs
  argsArray.forEach((arg) => {
    try {
      let [key, value] = arg.split("=");
      argsDict[key] = value;
    } catch (e) {
      // Continue silently on error
    }
  });

  // If "seed_id" is provided in the URL, fetch seed data from the server
  if ("seed_id" in argsDict) {
    console.log("Getting the seed from the server");

    let resp = await get_seed_from_server(argsDict["seed_id"]);

    // Assuming patchingResponse is available globally as an async function
    setTimeout(() => {
      window.apply_patch(resp, false);
    }, 0);
  }

  // Update the DOM: hide visual indicator and show tab-data
  document.getElementById("visual_indicator").setAttribute("hidden", "true");
  document.getElementById("tab-data").removeAttribute("hidden");
}

// Sleep function to run functions after X seconds
async function sleep(seconds, func, args) {
  setTimeout(function () {
    func(...args);
  }, seconds * 1000);
}
function save_text_as_file(text, file) {
  var blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  saveAs(blob, file);
}

window.onerror = function (error) {
  const banned_errors_text = [
    '"undefined" is not valid JSON', // Loading up the site without any cookies
    "Unexpected non-whitespace character after JSON at position", // Loading up the site when your cookies reflect a prior version
    "Unexpected non-whitespace character after JSON data at line", // Same as above
    "Unexpected token ; in JSON", // Token Error
    "Uncaught Error: Invalid Rom", // Token Error
  ];
  let is_banned = false;
  banned_errors_text.forEach((item) => {
    if (error.toString().toLowerCase().indexOf(item.toLowerCase()) > -1) {
      is_banned = true;
    }
  });
  if (!is_banned) {
    toast_alert(error.toString());
  }
};
function toast_alert(text) {
  try {
    _LTracker.push({ text: text, agent: user_agent });
  } catch {}
  generateToast(text, true);
}
function getFile(file) {
  // Synchronous XHR returning a Uint8Array of the raw bytes.
  //
  // This used to be an `$.ajax` call returning `responseText`, which worked
  // for text files but corrupted binary assets (PNGs, BPS, .bin) because
  // responseText normally decodes bytes as UTF-8. Every Python caller of
  // this helper wraps the result in `BytesIO(...)` / `Image.open(...)`,
  // so we need to return raw bytes.
  //
  // We keep this synchronous because all Python callers assume it is.
  //
  // Browsers (notably Firefox) forbid setting `responseType` on a sync XHR
  // in a window context, so we use the classic
  //   overrideMimeType("text/plain; charset=x-user-defined")
  // trick: the response becomes a string where each UTF-16 code unit
  // holds one raw byte in its low 8 bits. We then copy those into a
  // Uint8Array. This works in every modern browser.
  try {
    var xhr = new XMLHttpRequest();
    xhr.open("GET", file, false);
    if (typeof xhr.overrideMimeType === "function") {
      xhr.overrideMimeType("text/plain; charset=x-user-defined");
    }
    xhr.send(null);
    if (xhr.status !== 0 && (xhr.status < 200 || xhr.status >= 300)) {
      throw new Error("HTTP " + xhr.status + " for " + file);
    }
    var text = xhr.responseText || "";
    var out = new Uint8Array(text.length);
    for (var i = 0; i < text.length; i++) {
      out[i] = text.charCodeAt(i) & 0xff;
    }
    return out;
  } catch (e) {
    console.error("getFile failed for", file, e);
    throw e;
  }
}

var valid_extensions = [".bin", ".candy"];

function validFilename(filename, dir, valid_extension = null) {
  if (filename.includes(dir)) {
    if (valid_extension == null) {
      for (let v = 0; v < valid_extensions.length; v++) {
        var ext = valid_extensions[v];
        if (filename.slice(0 - ext.length) == ext) {
          return true;
        }
      }
    } else if (valid_extension == "image")  {
      const f_spl = filename.split(".");
      const f_ext = f_spl[f_spl.length - 1];
      return ["png", "jpg", "jpeg", "webp"].includes(f_ext);
    } else if (valid_extension == "image_meta")  {
      const f_spl = filename.split(".");
      const f_ext = f_spl[f_spl.length - 1];
      return ["png", "jpg", "jpeg", "webp", "json"].includes(f_ext);
    } else if (valid_extension == "image_gif")  {
      const f_spl = filename.split(".");
      const f_ext = f_spl[f_spl.length - 1];
      return ["png", "jpg", "jpeg", "webp", "gif"].includes(f_ext);
    } else if (valid_extension == "png_gif")  {
      const f_spl = filename.split(".");
      const f_ext = f_spl[f_spl.length - 1];
      return ["png", "gif"].includes(f_ext);
    } else {
      if (filename.slice(0 - valid_extension.length) == valid_extension) {
        return true;
      }
    }
  }
  return false;
}

function filterFilename(filename) {
  for (let v = 0; v < valid_extensions.length; v++) {
    var ext = valid_extensions[v];
    if (filename.slice(0 - ext.length) == ext) {
      return {
        file: filename.slice(0, 0 - ext.length),
        extension: ext,
      };
    }
  }
  return {
    file: filename,
    extension: 0,
  };
}

function createMusicLoadPromise(jszip, filename) {
  return new Promise((resolve, reject) => {
    jszip
      .file(filename)
      .async("Uint8Array")
      .then(function (content) {
        resolve({
          name: filterFilename(filename).file,
          file: content,
          extension: filterFilename(filename).extension,
        });
      });
  });
}

function sortLoadedMusic(musicList) {
  musicList.sort((a, b) => {
    const aName = a.name.toUpperCase();
    const bName = b.name.toUpperCase();
    if (aName < bName) {
      return -1;
    } else if (aName > bName) {
      return 1;
    } else {
      return 0;
    }
  });
}
var current_seed_data;
var cosmetics;
var cosmetic_names;
var cosmetic_extensions;
var cosmetic_truncated_names = {
  bgm: [],
  majoritems: [],
  minoritems: [],
  events: [],
};

async function load_music_file_from_db() {
  try {
    // If we actually have a file in the DB load it
    var db = musicdatabase.result;
    var tx = db.transaction("MusicStorage", "readwrite");
    var store = tx.objectStore("MusicStorage");

    // Get our music file
    var getMusicFile = store.get("music");
    getMusicFile.onsuccess = function () {
      // When we pull it from the DB load it in as a global var
      try {
        cosmetic_pack_event(getMusicFile.result.value, true);
        $("#music_file_text").attr("placeholder", "Using cached music file");
        $("#music_file_text").val("Using cached music file");
      } catch (error) {}
    };
  } catch (error) {
    console.log("Error accessing the music database:", error);
  }
}

function music_filebox() {
  var input = document.createElement("input");
  input.type = "file";
  input.accept = ".zip";

  input.onchange = (e) => {
    var file = e.target.files[0];
    $("#music_file_text").attr("placeholder", file.name);
    $("#music_file_text").val(file.name);
    // Get the original file
    try {
      var db = musicdatabase.result;
      var tx = db.transaction("MusicStorage", "readwrite");
      var store = tx.objectStore("MusicStorage");
      // Store it in the database
      store.put({ music: "music", value: file });
      console.log("Successfully stored file in the database.");
    } catch (error) {
      console.log("Error storing file in the database:", error);
    }
    // Make sure we load the file into the rompatcher
    cosmetic_pack_event(file);
  };

  input.click();
}

function cosmetic_pack_event(fileToLoad, isInitialLoad = false) {
  var fileReader = new FileReader();
  fileReader.onload = function (fileLoadedEvent) {
    var new_zip = new JSZip();
    new_zip.loadAsync(fileLoadedEvent.target.result).then(async function () {
      let bgm_promises = [];
      let majoritem_promises = [];
      let minoritem_promises = [];
      let event_promises = [];
      let transition_promises = [];
      let portal_promises = [];
      let painting_promises = [];
      let decal_promises = [];
      let arcade_promises = [];
      let reel_promises = [];
      let item_promises = [];
      let puzzle_promises = [];

      for (var filename of Object.keys(new_zip.files)) {
        if (validFilename(filename, "bgm/")) {
          bgm_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "majoritems/")) {
          majoritem_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "minoritems/")) {
          minoritem_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "events/")) {
          event_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/transitions/", ".png")) {
          transition_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/tns_portal/", "image")) {
          portal_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/paintings/", "image_meta")) {
          painting_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/decals/", "image_meta")) {
          decal_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/arcade_sprites/", ".png")) {
          arcade_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/reels/", "image_meta")) {
          reel_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/items/", ".png")) {
          item_promises.push(createMusicLoadPromise(new_zip, filename));
        } else if (validFilename(filename, "textures/facepuzzle/", "image")) {
          puzzle_promises.push(createMusicLoadPromise(new_zip, filename));
        }
      }

      let bgm_files = await Promise.all(bgm_promises);
      sortLoadedMusic(bgm_files);
      let majoritem_files = await Promise.all(majoritem_promises);
      sortLoadedMusic(majoritem_files);
      let minoritem_files = await Promise.all(minoritem_promises);
      sortLoadedMusic(minoritem_files);
      let event_files = await Promise.all(event_promises);
      sortLoadedMusic(event_files);
      let transition_files = await Promise.all(transition_promises);
      let portal_files = await Promise.all(portal_promises);
      let painting_files = await Promise.all(painting_promises);
      let decal_files = await Promise.all(decal_promises);
      let arcade_files = await Promise.all(arcade_promises);
      let reel_files = await Promise.all(reel_promises);
      let item_files = await Promise.all(item_promises);
      let puzzle_files = await Promise.all(puzzle_promises);

      let has_music = bgm_files.length > 0 || event_files.length > 0 || majoritem_files.length > 0 || minoritem_files.length > 0;

      cosmetics = {
        bgm: bgm_files.map((x) => x.file),
        majoritems: majoritem_files.map((x) => x.file),
        minoritems: minoritem_files.map((x) => x.file),
        events: event_files.map((x) => x.file),
        transitions: transition_files.map((x) => x.file),
        tns_portals: portal_files.map((x) => x.file),
        paintings: painting_files.map((x) => x.file),
        decals: decal_files.map((x) => x.file),
        arcade_sprites: arcade_files.map((x) => x.file),
        reel_sprites: reel_files.map((x) => x.file),
        item_sprites: item_files.map((x) => x.file),
        face_puzzles: puzzle_files.map((x) => x.file),
      };
      cosmetic_names = {
        bgm: bgm_files.map((x) => x.name),
        majoritems: majoritem_files.map((x) => x.name),
        minoritems: minoritem_files.map((x) => x.name),
        events: event_files.map((x) => x.name),
        transitions: transition_files.map((x) => x.name),
        tns_portals: portal_files.map((x) => x.name),
        paintings: painting_files.map((x) => x.name),
        decals: decal_files.map((x) => x.name),
        arcade_sprites: arcade_files.map((x) => x.name),
        reel_sprites: reel_files.map((x) => x.name),
        item_sprites: item_files.map((x) => x.name),
        face_puzzles: puzzle_files.map((x) => x.name),
      };
      cosmetic_extensions = {
        bgm: bgm_files.map((x) => x.extension),
        majoritems: majoritem_files.map((x) => x.extension),
        minoritems: minoritem_files.map((x) => x.extension),
        events: event_files.map((x) => x.extension),
      };

      update_music_select_options(isInitialLoad, has_music);
    });
  };

  fileReader.readAsArrayBuffer(fileToLoad);
}

function get_truncated_song_name(songName) {
  return songName.replaceAll(/[^A-Za-z0-9]/g, "");
}

function get_custom_song_display_name(songName) {
  let splitName = songName.split("/");
  let trimmedName = splitName[splitName.length - 1];
  return `Custom Song: ${trimmedName}`;
}

async function update_music_select_options(isInitialLoad, has_custom_music) {
  let customSongDict = {
    BGM: cosmetic_names.bgm,
    MajorItem: cosmetic_names.majoritems,
    MinorItem: cosmetic_names.minoritems,
    Event: cosmetic_names.events,
  };
  // Reset the global object storing truncated names.
  cosmetic_truncated_names = {
    bgm: [],
    majoritems: [],
    minoritems: [],
    events: [],
  };
  // Fix the music rando selections
  const els_no_music = document.getElementsByClassName("ui-music-no-cosmetic");
  const els_has_music = document.getElementsByClassName("ui-music-has-cosmetic");
  document.getElementById("music_is_custom").checked = has_custom_music;
  if (has_custom_music) {
    for (const el_0 of els_no_music) {
      el_0.setAttribute("hidden", "hidden");
    }
    for (const el_1 of els_has_music) {
      el_1.removeAttribute("hidden");
    }
  } else {
    for (const el_0 of els_no_music) {
      el_0.removeAttribute("hidden");
    }
    for (const el_1 of els_has_music) {
      el_1.setAttribute("hidden", "hidden");
    }
  }

  for (const [category, songs] of Object.entries(customSongDict)) {
    // Map each song's truncated name to its full string path.
    for (const song of songs) {
      if (category === "BGM") {
        cosmetic_truncated_names.bgm.push(get_truncated_song_name(song));
      } else if (category === "MajorItem") {
        cosmetic_truncated_names.majoritems.push(get_truncated_song_name(song));
      } else if (category === "MinorItem") {
        cosmetic_truncated_names.minoritems.push(get_truncated_song_name(song));
      } else {
        cosmetic_truncated_names.events.push(get_truncated_song_name(song));
      }
    }

    const dropdowns = document.getElementsByClassName(`${category}-select`);
    for (const dropdown of dropdowns) {
      // Only remove the custom-song options by setting innerHTML directly if needed
      let customOptionsExist = dropdown.querySelector(".custom-song");
      if (customOptionsExist) {
        const song_el = dropdown.getElementsByClassName("custom-song");
        for (let option of song_el) {
          option.remove();
        }
        // Clear the dropdown value if it was set to a custom song
        if (
          dropdown.value &&
          dropdown.querySelector(`[value="${dropdown.value}"].custom-song`)
        ) {
          dropdown.value = "";
        }
      }

      // Create a document fragment to hold the new custom options
      const fragment = document.createDocumentFragment();
      for (const song of songs) {
        const opt = document.createElement("option");
        opt.value = get_truncated_song_name(song);
        opt.innerHTML = get_custom_song_display_name(song);
        opt.classList.add("custom-song");
        fragment.appendChild(opt);
      }
      // Append all custom options at once to the dropdown
      dropdown.appendChild(fragment);
    }
  }

  // If this is the initial load, we want to read from the database and restore
  // custom song selections.
  // if (isInitialLoad) {
  //   let musicDb = await loadDataFromIndexedDB("saved_music");
  //   let musicDbContents = JSON.parse(musicDb);
  //   for (const [selectName, selectValue] of Object.entries(musicDbContents)) {
  //     selectElem = document.getElementById(selectName);
  //     selectElem.value = selectValue;
  //   }
  // }
}

jq = $;

async function savesettings() {
  const form = document.querySelector("form");

  // Collect form data and temporarily enable disabled inputs
  const disabledInputs = Array.from(form.querySelectorAll(":disabled"));
  disabledInputs.forEach((input) => input.removeAttribute("disabled"));

  const formData = new FormData(form);

  // Re-disable the inputs
  disabledInputs.forEach((input) => input.setAttribute("disabled", "disabled"));

  // Convert form data to JSON
  const json = Object.fromEntries(formData.entries());

  // Handle <select> elements
  const selects = document.getElementsByTagName("select");
  for (let select of selects) {
    if (select.classList.contains("selected")) {
      json[select.name] = Array.from(select.options)
        .filter((option) => option.selected)
        .map((option) => option.value);
    }

    if (select.id.startsWith("starting_moves_list_")) {
      json[select.id] = Array.from(select.options).map((option) =>
        option.id.slice(14)
      );
    }
  }

  // Handle dropdown multiselectors
  console.log("Saving Settings");
  let ddms_containers = document.getElementsByClassName("dropdown-multiselect");
  for (let ddms_ctr of ddms_containers) {
    const ddms = ddms_ctr.getElementsByClassName("dropdown-menu")[0];
    const checkboxes = Array.from(ddms.getElementsByTagName("input"));
    const checkedValues = checkboxes
      .filter((cb) => cb.checked)
      .map((cb) => cb.value);
    
    json[ddms.getAttribute('name')] = checkedValues;
  }

  let sjs_containers = document.getElementsByClassName("sortablejs");
  for (let element of sjs_containers) {
    const options = Array.from(element.getElementsByTagName("li"));
    json[element.getAttribute('name')] = options.map((option) => option.getAttribute("value"));
    // console.log(element.getAttribute('name'), json[element.getAttribute('name')])
  }

  // Handle inputs with specific naming convention
  // Changed with the new selectors list
  // document
  //   .querySelectorAll("input[name^='starting_move_box_']:checked")
  //   .forEach((input) => {
  //     if (input.id.includes("start")) {
  //       json[input.name] = "start";
  //     } else if (input.id.includes("random")) {
  //       json[input.name] = "random";
  //     }
  //   });
  // Save JSON data to IndexedDB
  await saveDataToIndexedDB("saved_settings", JSON.stringify(json));
}

// Music settings have to be saved separately, because the value we're trying
// to load may not exist on the page when load_data() is called.
// async function savemusicsettings() {
//   const musicJson = {};

//   document.querySelectorAll("select[id^='music_select_']").forEach((select) => {
//     musicJson[select.id] = select.value;
//   });

//   await saveDataToIndexedDB("saved_music", JSON.stringify(musicJson));
// }

const form_container = document.getElementById("form");
const form_inputs = form_container.getElementsByTagName("input");
const form_selects = form_container.getElementsByTagName("select");
const form_ddms = form_container.getElementsByClassName("dropdown-multiselect");
const form_sortable = form_container.getElementsByClassName("sortablejs");
for (let el of form_inputs) {
  el.addEventListener("input", scheduleSave);
  el.addEventListener("change", scheduleSave);
}
for (let el of form_selects) {
  el.addEventListener("click", scheduleSave);
  el.addEventListener("change", scheduleSave);
}
for (let el of form_selects) {
  el.addEventListener("change", scheduleSave);
}
for (let el of form_sortable) {
  el.addEventListener("change", scheduleSave);
}

// Sync homebrew_header checkboxes between Normal Generation and Patch File tabs
const homebrewHeaderNormal = document.getElementById("homebrew_header");
const homebrewHeaderPatch = document.getElementById("homebrew_header_patch");

if (homebrewHeaderNormal && homebrewHeaderPatch) {
  homebrewHeaderNormal.addEventListener("change", function() {
    if (homebrewHeaderPatch.checked !== this.checked) {
      homebrewHeaderPatch.checked = this.checked;
    }
  });

  homebrewHeaderPatch.addEventListener("change", function() {
    if (homebrewHeaderNormal.checked !== this.checked) {
      homebrewHeaderNormal.checked = this.checked;
    }
  });
}

let saveTimeout;
function scheduleSave() {
  if (saveTimeout) {
    clearTimeout(saveTimeout);
  }
  saveTimeout = setTimeout(() => {
    savesettings();
  }, 5000); // Save settings after 5s of inactivity after a call
}

window.addEventListener("beforeunload", () => {
  if (saveTimeout) {
    clearTimeout(saveTimeout);
    savesettings();
  }
});

function filebox() {
  var input = document.createElement("input");
  input.type = "file";
  input.accept = ".z64,.n64,.v64";

  input.onchange = async (e) => {
    var file = e.target.files[0];
    $("#rom").attr("placeholder", file.name);
    $("#rom").val(file.name);
    $("#rom_2").val(file.name);
    $("#rom_2").attr("placeholder", file.name);
    $("#rom_3").val(file.name);
    $("#rom_3").attr("placeholder", file.name);
    // Get the original file
    try {
      var db = romdatabase.result;
      var tx = db.transaction("ROMStorage", "readwrite");
      var store = tx.objectStore("ROMStorage");
      // Make sure we load the file into the rompatcher
      romFile = await new MarcFile(file, _parseROM);
      // Store it in the database
      await store.put({ ROM: "N64", value: file });
      console.log("Successfully stored file in the database.");
    } catch (error) {
      console.log("Error storing file in the database:", error);
    }
  };

  input.click();
}

// This works on all devices/browsers, and uses IndexedDBShim as a final fallback

var seeddatabase;
var settingsdatabase;
var musicdatabase;
var romdatabase;

function load_databases() {
  var indexedDB =
    window.indexedDB ||
    window.mozIndexedDB ||
    window.webkitIndexedDB ||
    window.msIndexedDB ||
    window.shimIndexedDB;
  // Open (or create) the database
  seeddatabase = indexedDB.open("SeedStorage", 1);
  settingsdatabase = indexedDB.open("SettingsDB", 1);
  musicdatabase = indexedDB.open("MusicStorage", 1);
  romdatabase = indexedDB.open("ROMStorage", 1);

  musicdatabase.onupgradeneeded = async function () {
    try {
      var musicdb = musicdatabase.result;
      musicdb.createObjectStore("MusicStorage", { keyPath: "music" });
    } catch {}
  };
  musicdatabase.onsuccess = async function () {
    load_music_file_from_db();
  };
  settingsdatabase.onupgradeneeded = async function () {
    try {
      var settingsdb = settingsdatabase.result;
      settingsdb.createObjectStore("saved_settings");
      preset_select_changed("default");
    } catch {}
  };
  settingsdatabase.onsuccess = async function () {
    load_data();
  };
  // Create the schema
  romdatabase.onupgradeneeded = async function () {
    try {
      var db = romdatabase.result;
      db.createObjectStore("ROMStorage", { keyPath: "ROM" });
    } catch {}
  };

  seeddatabase.onupgradeneeded = async function () {
    try {
      var seed_db = seeddatabase.result;
      seed_db.createObjectStore("SeedStorage", {
        keyPath: "id",
      });
    } catch {}
  };

  seeddatabase.onsuccess = async function () {
    load_old_seeds();
  };

  romdatabase.onsuccess = async function () {
    load_file_from_db();
  };
}

function write_seed_history(seed_id, seed_data, seed_hash) {
  // Get the original fiile
  try {
    var seed_db = seeddatabase.result;
    var seed_tx = seed_db.transaction("SeedStorage", "readwrite");
    var seed_store = seed_tx.objectStore("SeedStorage");
    // Store it in the database
    const now = new Date();
    seed_store.put({
      id: Math.random(),
      value: seed_data,
      hash: seed_hash,
      seed_id: seed_id,
      date: now,
    });
    // Write it to most_recent_seed_id and most_recent_seed_date on the UI page so we can display it
    document.getElementById("most_recent_seed_id").innerHTML =
      "<strong>Most Recent Seed ID:</strong> " + seed_id;
    document.getElementById("most_recent_seed_date").innerHTML =
      "<strong>Most Recent Seed Date:</strong> " +
      now.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
  } catch (error) {
    console.log(error);
  }
}

async function load_old_seeds() {
  try {
    // If we actually have a file in the DB load it
    var seed_db = seeddatabase.result;
    var seed_tx = seed_db.transaction("SeedStorage", "readwrite");
    var seed_store = seed_tx.objectStore("SeedStorage");

    var all_seeds = seed_store.getAll();
    all_seeds.onsuccess = function () {
      try {
        const hook = document.getElementById("pastgenlist");
        hook.innerHTML = "";
        var arrayLength = all_seeds.result.length;
        var sorted_array = all_seeds.result;
        sorted_array.sort(function (a, b) {
          return new Date(b.date) - new Date(a.date);
        });
        for (var i = 0; i < arrayLength; i++) {
          if (sorted_array[i].date == undefined) {
            seed_store.delete(sorted_array[i].id);
          }
          if (i > 10) {
            seed_store.delete(sorted_array[i].id);
          }
          document.getElementById("nav-pastgen-tab").style.display = "block";
          const hook = document.getElementById("pastgenlist");
          const option_el = document.createElement("option");
          const option_dt = sorted_array[i].date.toLocaleDateString(undefined, {
            year: "numeric",
            month: "short",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          });
          const option_str =
            option_dt + " (Seed: " + sorted_array[i].seed_id + ")";
          const option_txt = document.createTextNode(option_str);
          option_el.appendChild(option_txt);
          option_el.lanky_data = sorted_array[i].value;
          hook.appendChild(option_el);
        }
        // Write the most recent seed to the UI
        document.getElementById("most_recent_seed_id").innerHTML =
          "<strong>Most Recent Seed ID:</strong> " + sorted_array[0].seed_id;
        document.getElementById("most_recent_seed_date").innerHTML =
          "<strong>Most Recent Seed Date:</strong> " +
          sorted_array[0].date.toLocaleDateString(undefined, {
            year: "numeric",
            month: "short",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          });
      } catch {}
    };
  } catch {}
}

function get_previous_seed_data() {
  var sel = document.getElementById("pastgenlist");
  var text = sel.options[sel.selectedIndex].lanky_data;
  return text;
}
async function load_file_from_db() {
  try {
    // If we actually have a file in the DB load it
    var db = romdatabase.result;
    var tx = db.transaction("ROMStorage", "readwrite");
    var store = tx.objectStore("ROMStorage");

    // Get our ROM file
    var getROM = store.get("N64");
    getROM.onsuccess = async function () {
      // When we pull it from the DB load it in as a global var
      try {
        // Disable the generate seed button if we have a ROM
        romFile = await new MarcFile(getROM.result.value);
        window.romFile = romFile;
        console.log("ROM Loaded from database");
        document.getElementById("rom").placeholder = "Using cached ROM";
        document.getElementById("rom").value = "Using cached ROM";
        document.getElementById("rom_2").placeholder = "Using cached ROM";
        document.getElementById("rom_2").value = "Using cached ROM";
        document.getElementById("rom_3").placeholder = "Using cached ROM";
        document.getElementById("rom_3").value = "Using cached ROM";
        // On each of these set the class to "is-valid" to show the user it's been loaded
        document.getElementById("rom").classList.add("is-valid");
        document.getElementById("rom_2").classList.add("is-valid");
        document.getElementById("rom_3").classList.add("is-valid");
        try_to_load_from_args();
      } catch {
        console.log("Failed to load ROM from database");
        try_to_load_from_args();
      }
    };
  } catch {
    try_to_load_from_args();
  }
}
var w;
var CurrentRomHash;

function base64ToArrayBuffer(base64) {
  var binaryString = atob(base64);
  var bytes = new Uint8Array(binaryString.length);
  for (var i = 0; i < binaryString.length; i++) {
    bytes[i] = binaryString.charCodeAt(i);
  }
  return bytes.buffer;
}

function to2Digit(value) {
  if (value >= 10) {
    return value;
  }
  return `0${value}`;
}

let gen_error_count = 0;
let previous_queue_position = null;

function pushToHistory(message, emphasize = false) {
  let prog_hist = document.getElementById("progress-history");
  const old_history = prog_hist.innerHTML;
  var dt = new Date();
  let emph_start = "";
  let emph_end = "";
  if (emphasize) {
    emph_start = "<span style='font-size:21px'>";
    emph_end = "</span>";
  }
  const new_history = `${old_history}${emph_start}[${to2Digit(
    dt.getHours()
  )}:${to2Digit(dt.getMinutes())}:${to2Digit(
    dt.getSeconds()
  )}] ${message}${emph_end}<br />`;
  prog_hist.innerHTML = new_history;
  prog_hist.scrollTop = prog_hist.scrollHeight;
}

function postToastMessage(message, is_warning, progress_ratio) {
  // Write Toast
  $("#progress-text").text(message);
  pushToHistory(
    message
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;")
  );
  // Handle Progress Bar
  let perc = Math.floor(100 * progress_ratio);
  if (is_warning) {
    document.getElementById("progress-fairy").style.display = "none";
    const img_data = document.getElementById("progress-dead").src;
    document.getElementById("progress-dead").style.display = "";
    document.getElementById("progress-dead").src = "";
    document.getElementById("progress-dead").src = img_data;
    setTimeout(() => {
      document.getElementById("progress-dead").style.display = "none";
    }, 1000);
    gen_error_count += 1;
    if (gen_error_count >= 3) {
      pushToHistory(
        `You have failed generation ${gen_error_count} times. We would highly advise you report this as a bug to the developers at <a href='discord.dk64randomizer.com' class='no-decoration'>the discord</a> or <a href='https://github.com/2dos/DK64-Randomizer/issues/new' class='no-decoration'>GitHub</a>`,
        true
      );
    }
    document.getElementById("close-modal").style.display = "";
    document.getElementById("close-modal-btn").addEventListener("click", () => {
      hideModal();
    });
  } else {
    document.getElementById("progress-fairy").style.display = "";
    document.getElementById("progress-dead").style.display = "none";
    $("#patchprogress").width(`${perc}%`);
    document.getElementById("close-modal").style.display = "none";
  }
}

function hideModal() {
  $("#progressmodal").modal("hide");
  postToastMessage("Initializing", false, 0);
  document.getElementById("progress-history").innerHTML = "";
  previous_queue_position = null;
}

function wipeToastHistory() {
  document.getElementById("progress-history").innerHTML = "";
  previous_queue_position = null;
}
var sent_generating_status = false;
function query_seed_status(url, task_id) {
  $.ajax(url + "/task-status/" + task_id, {
    success: function (data, textStatus, xhr) {
      if (data["status"] == "queued") {
        console.log("seed gen waiting in queue");
        const position = data["position"];
        postToastMessage("Seed is in Position: " + position, false, 0.4);
        sent_generating_status = false;
        setTimeout(function () {
          query_seed_status(url, task_id);
        }, 5000);
      } else if (data["status"] == "started") {
        if (!sent_generating_status) {
          postToastMessage("Seed is generating", false, 0.6);
        }
        sent_generating_status = true;

        setTimeout(function () {
          query_seed_status(url, task_id);
        }, 5000);
      } else if (data["status"] == "finished") {
        postToastMessage(
          "Seed Generation Complete, applying cosmetics",
          false,
          0.8
        );
        sent_generating_status = false;
        window.apply_patch(data["result"]["patch"], true);
      } else if (data["status"] == "failed") {
        const resp = data["responseJSON"];
        if (resp && resp["error"]) {
          postToastMessage(resp["error"], true, 1);
        } else {
          postToastMessage("Something went wrong please try again", true, 1);
        }
        sent_generating_status = false;
      }
    },
    error: function (data, textStatus, xhr) {
      const resp = data["responseJSON"];
      if (resp && resp["error"]) {
        postToastMessage(resp["error"], true, 1);
      } else {
        postToastMessage("Something went wrong please try again", true, 1);
      }
    },
  });
}

function submit_seed_generation(url, json, branch) {
  $.ajax({
    type: "POST",
    url: url + "/submit-task?branch=" + branch,
    data: JSON.stringify({
      settings_data: json,
    }),
    contentType: "application/json",
    success: function (data, textStatus, xhr) {
      const task_id = data["task_id"];
      const priority = data["priority"];
      postToastMessage(
        "Seed has been queued in the " + priority + " Priority Queue",
        false,
        0.3
      );
      query_seed_status(url, task_id);
    },
    error: function (data, textStatus, xhr) {
      postToastMessage("Something went wrong please try again", true, 1);
    },
  });
}
function getStringFile(file) {
  return $.ajax({
    type: "GET",
    url: file,
    async: false,
  }).responseText;
}
// if the tab is set to seed info get the generate_seed button and change the text to "Download Seed" we want to check this on every nav tab change
function check_seed_info_tab() {
  if (
    document.getElementById("nav-settings-tab").classList.contains("active")
  ) {
    document.getElementById("generate_seed").value = "Download Seed";
    document.getElementById("generate_seed").onclick = null;
    document.getElementById("generate_seed").onclick = function () {
      apply_download();
    };
  } else {
    // if document.getElementById("download_patch_file").checked set it to Generate Patch File
    if (document.getElementById("download_patch_file").checked) {
      document.getElementById("generate_seed").value = "Generate Patch File";
    } else {
      document.getElementById("generate_seed").value = "Generate Seed";
    }
    // Remove the onclick event
    document.getElementById("generate_seed").onclick = null;
    document.getElementById("generate_seed").onclick = function () {
      document.getElementById("trigger_download_event").click();
    };
  }
}
function toggleDelayedSpoilerLogInput() {
  var generateSpoilerLogCheckbox = document.getElementById(
    "delayed_spoilerlog_container"
  );
  if (!document.getElementById("generate_spoilerlog").checked) {
    generateSpoilerLogCheckbox.removeAttribute("hidden");
  } else {
    generateSpoilerLogCheckbox.setAttribute("hidden", "");
  }
}

function saveDataToIndexedDB(key, value) {
  try {
    var settingsdb = settingsdatabase.result;
    transaction = settingsdb.transaction("saved_settings", "readwrite");
    objectStore = transaction.objectStore("saved_settings");
    objectStore.put(value, key);
  } catch {}
}

function loadDataFromIndexedDB(key) {
  return new Promise((resolve, reject) => {
    try {
      var settingsdb = settingsdatabase.result;
      let transaction = settingsdb.transaction("saved_settings", "readonly");
      let objectStore = transaction.objectStore("saved_settings");
      var request = objectStore.get(key);
      request.onerror = function (event) {
        reject("Transaction error: " + event.target.errorCode);
      };

      request.onsuccess = function (event) {
        var value = event.target.result;
        resolve(value);
      };
    } catch {
      reject("Read Error");
    }
  });
}

function check_spoiler_unlocked(hash) {
  console.log("Checking for Unlocked spoiler log");
  // GET to localhost:8000/get_spoiler_log with the args hash with search_query as the value
  // Get the website location
  if (window.location.hostname == "dev.dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_spoiler_log?branch=dev";
  } else if (window.location.hostname == "dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_spoiler_log?branch=stable";
  } else {
    var url = "http://localhost:8000/api/get_spoiler_log?branch=dev";
  }
  $.ajax({
    url: url,
    type: "GET",
    data: {
      hash: hash,
    },
    success: function (data, textStatus, xhr) {
      if (xhr.status === 200) {
        console.log("Success");
        document.getElementById("download_unlocked_spoiler_button").removeAttribute("hidden");
        document.getElementById("download_spoiler_button").hidden = true;
        document.getElementById("download_unlocked_spoiler_button").onclick = () => unlock_spoiler_log(hash);
      } else if (xhr.status === 425) {
        console.log("Not unlocked yet");
        document.getElementById("download_unlocked_spoiler_button").hidden = true;
        document.getElementById("download_spoiler_button").removeAttribute("hidden");
      }
    }

  });
}

function unlock_spoiler_log(hash) {
  console.log("Unlocking spoiler log");
  // GET to localhost:8000/get_spoiler_log with the args hash with search_query as the value
  // Get the website location
  if (window.location.hostname == "dev.dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_spoiler_log?branch=dev";
  } else if (window.location.hostname == "dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_spoiler_log?branch=stable";
  } else {
    var url = "http://localhost:8000/api/get_spoiler_log?branch=dev";
  }
  $.ajax({
    url: url,
    type: "GET",
    data: {
      hash: hash,
    },
    success: function (data, textStatus, xhr) {
      if (xhr.status === 200) {
        console.log("Success");
        save_text_as_file(
          JSON.stringify(data, null, 2),
          document.getElementById("generated_seed_id").innerHTML +
            "-spoilerlog.json"
        );
      } else if (xhr.status === 425) {
        console.log("Not unlocked yet");
        // set the contents of spoiler_log_download_messages to "The spoiler log is not unlocked yet."
        document.getElementById("spoiler_log_download_messages").innerHTML =
          "The spoiler log is not unlocked yet.";
        // display download_modal
        $("#download_modal").modal("show");
        // hide the modal after 5 seconds
        setTimeout(function () {
          $("#download_modal").modal("hide");
        }, 5000);
      } else {
        console.log("Spoiler log is no longer available");
        // set the contents of spoiler_log_download_messages to "The spoiler log is no longer available."
        document.getElementById("spoiler_log_download_messages").innerHTML =
          "The spoiler log is no longer available.";
        // display download_modal
        $("#download_modal").modal("show");
        // hide the modal after 5 seconds
        setTimeout(function () {
          $("#download_modal").modal("hide");
        }, 5000);
      }
    },
    error: function (xhr, textStatus, errorThrown) {
      console.log("Error:", errorThrown);
      // set the contents of spoiler_log_download_messages to "There was an error downloading the spoiler log."
      document.getElementById("spoiler_log_download_messages").innerHTML =
        "There was an error downloading the spoiler log.";
      // display download_modal
      $("#download_modal").modal("show");
      // hide the modal after 5 seconds
      setTimeout(function () {
        $("#download_modal").modal("hide");
      }, 5000);
    },
  });
}

function get_seed_from_server(hash) {
  // GET to localhost:8000/get_spoiler_log with the args hash with search_query as the value
  // Get the website location
  if (window.location.hostname == "dev.dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_seed";
  } else if (window.location.hostname == "dk64randomizer.com") {
    var url = "https://api.dk64rando.com/api/get_seed";
  } else {
    var url = "http://localhost:8000/api/get_seed";
  }
  // Make the ajax call synchronously
  return_data = $.ajax({
    url: url,
    async: false,
    type: "GET",
    data: {
      hash: hash,
    },
    success: function (data, textStatus, xhr) {
      if (xhr.status === 200) {
        return data;
      } else {
        document.getElementById("spoiler_log_download_messages").innerHTML =
          "Seed is no longer available.";
        // display download_modal
        $("#download_modal").modal("show");
        // hide the modal after 5 seconds
        setTimeout(function () {
          $("#download_modal").modal("hide");
        }, 5000);
        return_data = "Seed is no longer available.";
        return return_data;
      }
    },
    error: function (xhr, textStatus, errorThrown) {
      console.log("Error:", errorThrown);
      document.getElementById("spoiler_log_download_messages").innerHTML =
        "There was an error downloading the seed.";
      // display download_modal
      $("#download_modal").modal("show");
      // hide the modal after 5 seconds
      setTimeout(function () {
        $("#download_modal").modal("hide");
      }, 5000);
      return_data = "There was an error downloading the seed.";
      return return_data;
    },
  });
  // wait for the ajax call to finish
  while (return_data.readyState != 4) {
    sleep(1);
  }
  return return_data.responseText;
}

function should_reset_select_on_preset(selectElement) {
  /** Return true if the element should be reset when applying a preset. */
  if (document.querySelector("#nav-cosmetics").contains(selectElement)) {
    return false;
  }
  if (document.querySelector("#nav-music").contains(selectElement) === true) {
    return false;
  }
  if (selectElement.name.startsWith("plando_")) {
    return false;
  }
  // This should now be obsolete, because of the #nav-music clause
  if (selectElement.name.startsWith("music_select_")) {
    return false;
  }
  if (selectElement.id === "random-weights") {
    return false;
  }
  return true;
}

// Bind click event for "apply_preset"
async function preset_select_changed(event) {
  /** Trigger a change of the form via the JSON templates. */
  // Disable the generate seed button
  document.getElementById("generate_seed").disabled = true;
  // Variable to denote that the generate seed button should not be activated by outside functions
  document.getElementById("generate_seed").setAttribute("loading_settings", "true");
  // Run trigger_presets_event in set timeout to allow the button to disable
  setTimeout(() => {
    trigger_preset_event(event);
    setTimeout(() => {
      document.getElementById("generate_seed").disabled = false;
      document.getElementById("generate_seed").removeAttribute("loading_settings");
    }, 2000);
  }, 0);
}
function trigger_preset_event(event) {
  const element = document.getElementById("presets");
  let presets = null;
  // if event is a string lets select the second option in the progressions_presets
  if (typeof event === "string" || event === "default") {
    for (const val of progression_presets) {
      if (val.name === "Beginner Settings") {
        presets = val;
        break;
      }
    }
  } else {
    for (const val of progression_presets) {
      if (val.name === element.value) {
        presets = val;
        break;
      }
    }
  }

  if (presets && "settings_string" in presets) {
    // Define a queue to batch DOM updates
    const updateQueue = [];

    import_settings_string_internal(presets.settings_string)
      .then(() => {
        generateToast(
          `"${presets.name}" preset applied.<br />All non-cosmetic settings have been overwritten.`
        );
      })
      .catch((error) => {
        generateToast(`Could not apply the "${presets.name}" preset: ${error.message}`, true);
      });
  }
}

// on the id presets if the index is changed to not 0 enable the apply_preset button
// if its 0 disable the apply_preset button
function disable_apply_preset_button() {
  if (document.getElementById("presets").selectedIndex === 0) {
    document.getElementById("apply_preset").disabled = true;
  } else {
    document.getElementById("apply_preset").disabled = false;
  }
}
document
  .getElementById("presets")
  .addEventListener("change", disable_apply_preset_button);

document
  .getElementById("apply_preset")
  .addEventListener("click", preset_select_changed);



function set_preset_options() {
  // Set the Blocker presets on the page

  // Check what the selected dropdown item is
  let element = document.getElementById("presets");
  let children = [];

  // Find all the items in the dropdown
  for (let child of element.children) {
    children.push(child.value);
  }

  // Find out dropdown item and set our selected item text to it
  for (let val of progression_presets) {
    if (!children.includes(val.name)) {
      let opt = document.createElement("option");
      opt.value = val.name;
      opt.innerHTML = val.name;
      opt.title = val.description;
      element.appendChild(opt);

      if (val.name === "-- Select a Preset --") {
        opt.disabled = true;
        opt.hidden = true;
      }
    }
  }

  // Set the default value of the dropdown
  $("#presets").val("-- Select a Preset --");
  // Disable the apply_preset button
  document.getElementById("apply_preset").disabled = true;
  // Toggle elements and update the page according to the preset
  toggle_logic_type(null);
  toggle_bananaport_selector();
  update_door_one_num_access();
  update_door_two_num_access();
  update_win_con_num_access();
  update_prog_hint_num_access();
  update_hint_door_num_access();
  update_pause_hint_num_access();
  update_blocker_num_access();
  update_ice_trap_count();
  update_all_trap_weights();
  getTotalItemCounts();
  let local_trap_weight_reset = false;
  Object.keys(default_trap_weights).forEach(stg => {
    local_trap_weight_reset = update_trap_weight(document.getElementById(stg), default_trap_weights[stg], local_trap_weight_reset);
  })
  update_troff_number_access();
  update_lives_access();
  update_lives_count();
  item_req_update("medal_jetpac_behavior", "medal_jetpac_behavior_container", "medal_requirement", 0, 40);
  item_req_update("pearl_mermaid_behavior", "pearl_mermaid_behavior_container", "mermaid_gb_pearls", 0, 5);
  item_req_update("fairy_queen_behavior", "fairy_queen_behavior_container", "rareware_gb_fairies", 0, 20);
  item_req_update("cb_medal_behavior_new", "cb_medal_behavior_new_container", "medal_cb_req", 1, 100);

  // // Load the data
  // load_data();
}

function set_random_weights_options() {
  // Set the random settings presets on the page

  let element = document.getElementById("random-weights");
  let children = [];

  // Take note of the items currently in the dropdown
  for (let child of element.children) {
    children.push(child.value);
  }

  // Add all of the random weights presets
  for (let val of random_settings_presets) {
    if (!children.includes(val.name)) {
      let opt = document.createElement("option");
      opt.value = val.name;
      opt.innerHTML = val.name;
      opt.title = val.description;
      element.appendChild(opt);

      // Select the "Standard" preset by default
      if (val.name === "Standard") {
        opt.selected = true;
      }
    }
  }
}

function load_data() {
  try {
    initialize_sliders();
    const settingsdb = settingsdatabase.result;
    const transaction = settingsdb.transaction("saved_settings", "readonly");
    const objectStore = transaction.objectStore("saved_settings");
    const getRequest = objectStore.get("saved_settings");

    getRequest.onerror = () =>
      console.error("Failed to retrieve saved settings");

    getRequest.onsuccess = async () => {
      try {
        if (getRequest.result) {
          const json = JSON.parse(getRequest.result);
          if (json) {
            load_settings(json);
          }
        } else {
          trigger_ui_update();
        }
      } catch (error) {
        console.error("Error parsing settings:", error);
        preset_select_changed("default");
      }
    };
  } catch (error) {
    console.error("Error initializing settings:", error);
    preset_select_changed("default");
  }
}

function initialize_sliders() {
  const inputs = document.querySelectorAll("input[data-slider-value]");
  inputs.forEach((input) => {
    if (!input.hasAttribute("data-slider-initialized")) {
      input.setAttribute("data-slider-initialized", "true");
      $("#" + input.name).slider(); // Replace jQuery if possible with vanilla JS slider initialization
    }
  });
}
function load_settings(json) {
  // if enable_plandomizer is not checked, remove every setting from the json that starts with plando_
  if (!json["enable_plandomizer"]) {
    for (const key in json) {
      if (key.startsWith("plando_")) {
        delete json[key];
      }
    }
  }
  // If enable_plandomizer is checked, remove just that setting from the json
  if (json["enable_plandomizer"]) {
    delete json["enable_plandomizer"];
  }
  const form = document.getElementById("form");
  const inputs = form.getElementsByTagName("input");
  const selects = form.getElementsByTagName("select");
  const dropdowns = form.querySelectorAll(".dropdown-multiselect .dropdown-menu");
  const sortables = form.getElementsByClassName("sortablejs");
  const all_elements = [
    ...inputs,
    ...selects,
    ...dropdowns,
    ...sortables,
  ];
  const elementsCache = Object.fromEntries(
    Object.keys(json).map((key) => [
      key,
      Array.from(all_elements).filter((el) => el.getAttribute("name") === key),
    ])
  );

  // Define a queue to batch DOM updates
  const updateQueue = [];
  let updated_values = [];
  for (const [key, value] of Object.entries(json)) {
    const elements = elementsCache[key];
    if (!elements?.length) continue;

    const element = elements[0];

    updateQueue.push(() => {
      let valueChanged = false;

      // Boolean values for checkboxes
      if (value === "True" || value === "False") {
        if (element.tagName === "SELECT") {
          const legacyValue = element.getAttribute(value === "True" ? "data-legacy-on" : "data-legacy-off");
          if (legacyValue !== null && element.value !== legacyValue) {
            element.value = legacyValue;
            valueChanged = true;
          }
          return;
        }
        if (element.checked !== (value === "True")) {
          element.checked = value === "True";
          valueChanged = true;
        }
        return;
      }

      // Radio button handling for "starting_move_box"
      if (key.includes("starting_move_box")) {
        elements.forEach((button) => {
          if (button.checked !== button.id.includes(value)) {
            button.checked = button.id.includes(value);
            valueChanged = true;
          }
        });
        return;
      }

      if (
        element.getAttribute("name").startsWith("starting_moves_list_") &&
        !element.getAttribute("name").startsWith("starting_moves_list_count")
      ) {
        const select = document.getElementById(key);
        json[key].forEach((value) => {
          const existing_option = document.getElementById(
            "starting_move_" + value
          );
          const parentSelect = existing_option.parentNode;
          if (existing_option.parentNode !== select) {
            parentSelect.removeChild(existing_option);
            select.appendChild(existing_option);
            valueChanged = true;
          }
        });
        return;
      }

      try {
        // Check for noUiSlider changes
        if (element.hasAttribute("data-slider-value")) {
          const slider = document.getElementById(key);
          if (slider?.noUiSlider?.get() != value) {
            slider.noUiSlider.set(value);
            valueChanged = true;
          }
        } else if (element.value !== value) {
          element.value = value;
          valueChanged = true;
        }

        // Multiple selection for elements with "selected" class
        if (element.classList.contains("selected")) {
          const currentValues = Array.from(element.options)
            .filter((option) => option.selected)
            .map((option) => option.value);
          if (JSON.stringify(currentValues) !== JSON.stringify(value)) {
            Array.from(element.options).forEach((option) => {
              option.selected = value.includes(option.value);
            });
            valueChanged = true;
          }
        }

        // Dropdown Multiselector
        if (element.classList.contains("dropdown-menu")) {
          const checkboxes = Array.from(element.getElementsByTagName("input"));
          const currentValues = checkboxes.filter(option => option.checked).map(option => option.value);
          let selectedCount = 0;
          if (JSON.stringify(currentValues) !== JSON.stringify(value)) {
            checkboxes.forEach((option) => {
              option.checked = value.includes(option.value);
              if (value.includes(option.value)) {
                selectedCount++;
              }
            });
            valueChanged = true;
          }
          element.parentNode.querySelector(".dropdown-toggle>span").innerText = `${selectedCount} item${selectedCount == 1 ? '' : 's'} selected`;
        }

        if (element.classList.contains("sortablejs")) {
          const options = Array.from(element.getElementsByTagName("li"));
          const currentValues = options.map(option => option.value);
          const grandparent = element.parentElement.parentElement;
          const items_list = JSON.parse(grandparent.getAttribute("data-items")).filter(k => !k.is_check);
          const checks_list = JSON.parse(grandparent.getAttribute("data-items")).filter(k => k.is_check);
          const list_count = parseInt(grandparent.getAttribute("data-count"));
          const list_predicate = grandparent.getAttribute("data-predicate");
          let valid = true;
          if (list_predicate == "item_rando_list_") {
              let total_settings_list_items = [];
              let total_settings_list_checks = [];
              for (let i = 0; i < list_count; i++) {
                  total_settings_list_items = total_settings_list_items.concat(json[`${list_predicate}${i}`]);
                  total_settings_list_checks = total_settings_list_checks.concat(json[`${list_predicate}${i + list_count}`]);
              }
              if ([...new Set(total_settings_list_items)].length != items_list.length) {
                  valid = false;
              }
              if ([...new Set(total_settings_list_checks)].length != checks_list.length) {
                  valid = false;
              }
              total_settings_list_items.forEach(value => {
                  if (items_list.filter(k => k.value == value).length == 0) {
                      valid = false;
                  }
              });
              total_settings_list_checks.forEach(value => {
                  if (checks_list.filter(k => k.value == value).length == 0) {
                      valid = false;
                  }
              });
          } else {
              let total_settings_list = [];
              for (let i = 0; i < list_count; i++) {
                  total_settings_list = total_settings_list.concat(json[`${list_predicate}${i}`]);
              }
              valid = total_settings_list.length == items_list.length;
              total_settings_list.forEach(value => {
                  if (items_list.filter(k => k.value == value).length == 0) {
                      valid = false;
                  }
              });
          }
          if (valid) {
            if (JSON.stringify(currentValues) !== JSON.stringify(value)) {
              // Find the selected option by the value of the option
              element.innerHTML = "";
              value.forEach(opt => {
                const option = document.createElement("li");
                option.classList.add("list-group-item");
                option.classList.add("d-flex");
                option.setAttribute("value", opt);
                const span0 = document.createElement("span");
                span0.classList.add("fs-6");
                span0.classList.add("d-flex");
                const i_handle = document.createElement("i");
                i_handle.classList.add("fas");
                i_handle.classList.add("fa-arrows-alt");
                i_handle.classList.add("handle");
                i_handle.style.height = "20px";
                i_handle.style.width = "20px";
                i_handle.style["padding-right"] = "5px";
                i_handle.setAttribute("title", "Drag to Move");
                const i_clone = document.createElement("i");
                i_clone.classList.add("fas");
                i_clone.classList.add("fa-clone");
                i_clone.classList.add("clone-btn");
                i_clone.style.height = "20px";
                i_clone.style.width = "20px";
                i_clone.style["padding-right"] = "5px";
                i_clone.setAttribute("title", "Drag to Clone");
                span0.appendChild(i_handle)
                span0.appendChild(i_clone)
                option.appendChild(span0)
                const span1 = document.createElement("span");
                span1.classList.add("flex-grow-1");
                let opt_name = "";
                let opt_tooltip = "";
                let opt_checks = "";
                let opt_items = "";
                let opt_tied_item = "";
                items_list.concat(checks_list).forEach(k => {
                  if (k.value == opt) {
                      opt_name = k.name;
                      opt_tooltip = k.tooltip;
                      if (list_predicate == "item_rando_list_") {
                        opt_checks = k.check_count;
                        opt_items = k.item_count;
                        if (k.is_check) {
                          option.classList.add("ischeck");
                        } else if (k.is_dummy) {
                          option.classList.add("show-if-ir-decouple");
                          if (json["decouple_item_rando"] == "True") {
                            option.classList.remove("d-flex");
                            option.classList.add("d-none");
                          }
                        }
                        opt_tied_item = k.tied ? k.tied : "";
                      }
                  }
                })
                if (opt_name != "") {
                  span1.innerText = opt_name; // Not sure what to do for this
                  option.title = opt_tooltip;
                  if (list_predicate == "item_rando_list_") {
                    option.setAttribute("check_count", opt_checks);
                    option.setAttribute("items_count", opt_items);
                    option.setAttribute("tied_item", opt_tied_item);
                  }
                  option.appendChild(span1);
                  element.appendChild(option);
                }
              });
              valueChanged = true;
            }
          } else {
            console.log("Invalid sortable during init");
          }
          if (list_predicate == "item_rando_list_") {
            // console.log("Dispatching list predicate event")
            updateCheckItemCounter(grandparent);
          }
        }
      } catch (e) {
        console.error(`Error setting value for ${key}:`, e);
      }

      // Trigger a click event if the value has changed
      if (valueChanged) {
        updated_values.push(element);
      }
    });
  }

  // Process the update queue in batches to avoid blocking
  function processQueue() {
    const batchSize = 10; // Adjust batch size based on performance needs
    for (let i = 0; i < batchSize && updateQueue.length; i++) {
      const updateFn = updateQueue.shift();
      updateFn();
    }

    if (updateQueue.length > 0) {
      requestAnimationFrame(processQueue);
    } else {
      trigger_ui_update();
    }
  }

  requestAnimationFrame(processQueue);
  
  // Sync homebrew_header checkboxes after loading settings
  const homebrewHeaderNormal = document.getElementById("homebrew_header");
  const homebrewHeaderPatch = document.getElementById("homebrew_header_patch");
  if (homebrewHeaderNormal && homebrewHeaderPatch) {
    // If either checkbox has a value from saved settings, sync both
    if (json["homebrew_header"] !== undefined) {
      homebrewHeaderPatch.checked = homebrewHeaderNormal.checked;
    } else if (json["homebrew_header_patch"] !== undefined) {
      homebrewHeaderNormal.checked = homebrewHeaderPatch.checked;
    }
  }
  
  // // Dispatch all the click events after the values have been set
  // // Batch dispatch click events to avoid performance issues
  // function batchDispatchClickEvents(elements) {
  //   const batchSize = 10; // Adjust batch size based on performance needs
  //   let index = 0;

  //   function processBatch() {
  //     for (let i = 0; i < batchSize && index < elements.length; i++, index++) {
  //       console.log("Triggering click event for", elements[index]);
  //       elements[index].dispatchEvent(new Event("change"));
  //     }

  //     if (index < elements.length) {
  //       requestAnimationFrame(processBatch);
  //     }
  //   }

  //   requestAnimationFrame(processBatch);
  // }

  // batchDispatchClickEvents(updated_values);
}

function trigger_ui_update() {
  const apply_preset_element = document.getElementById("apply_preset");
  if (apply_preset_element) {
    apply_preset_element.dispatchEvent(new Event("custom-update-ui-event"));
  }
}

// Ensure all functions are defined before calling them
async function initialize() {
  // Call the function on page load to set the initial state
  await load_databases();
  await toggleDelayedSpoilerLogInput();
  await check_seed_info_tab();
  // check on any button with the nav-item class is clicked
  const nav_items = document.getElementById("rando_tabs").getElementsByTagName("a");
  for (let item of nav_items) {
    item.addEventListener("click", async () => {
      await check_seed_info_tab();
    });
  }
  await set_preset_options();
  await disable_apply_preset_button();
  await set_random_weights_options();
}
// Initialize after ensuring all functions are loaded
initialize();
