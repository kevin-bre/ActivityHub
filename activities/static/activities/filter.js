// Updates the list while typing, without reloading the whole page
const form = document.getElementById("filter");
const results = document.getElementById("results");
let timer;
let request;

async function update() {
  request?.abort();
  request = new AbortController();
  const url = "?" + new URLSearchParams(new FormData(form));
  try {
    const response = await fetch(url, { signal: request.signal });
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    results.innerHTML = page.getElementById("results").innerHTML;
    history.replaceState(null, "", url);
    document.dispatchEvent(new Event("results-updated"));
  } catch (error) {
    if (error.name !== "AbortError") form.submit();
  }
}

form.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(update, 250);
});
