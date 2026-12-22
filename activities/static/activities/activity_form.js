// Offers only locations where the chosen sport is possible. Options are removed instead of
// hidden, because Safari still shows hidden ones.
const sportSelect = document.getElementById("id_sport");
const locationSelect = document.getElementById("id_location");
const allOptions = [...locationSelect.options];

function showMatchingLocations() {
  const sport = sportSelect.value;
  const chosen = locationSelect.value;
  const matching = allOptions.filter(
    (option) => !sport || !option.value || option.dataset.sports.split(" ").includes(sport)
  );
  locationSelect.replaceChildren(...matching);
  locationSelect.value = matching.some((option) => option.value === chosen) ? chosen : "";
}

sportSelect.addEventListener("change", showMatchingLocations);
showMatchingLocations();
