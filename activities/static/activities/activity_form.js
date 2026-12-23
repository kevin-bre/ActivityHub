// Shows only locations where the chosen sport is possible
const locations = document.querySelectorAll("#locations label");

function showMatchingLocations() {
  const sport = document.querySelector("#sports input:checked")?.value;
  for (const label of locations) {
    label.hidden = Boolean(sport) && !label.dataset.sports.split(" ").includes(sport);
    if (label.hidden) label.querySelector("input").checked = false;
  }
}

document.getElementById("sports").addEventListener("change", showMatchingLocations);
showMatchingLocations();

// Plus and minus buttons for the number of people
for (const button of document.querySelectorAll("[data-step]")) {
  button.addEventListener("click", () => {
    const input = document.getElementById("id_max_participants");
    if (button.dataset.step > 0) input.stepUp();
    else input.stepDown();
  });
}
