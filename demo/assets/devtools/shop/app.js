const tripList = document.querySelector("#trips");

async function getJson(url) {
  const response = await fetch(url);
  return response.json();
}

function tripCard(trip) {
  const card = document.createElement("article");
  const saving = trip.offer.percent;
  const price = trip.price * (1 - saving / 100);
  card.innerHTML = `
    <h2>${trip.name}</h2>
    <p>${trip.about}</p>
    <p class="price">$${price.toFixed(2)}${saving ? ` <s>$${trip.price.toFixed(2)}</s>` : ""}</p>
    <button>Book</button>`;
  return card;
}

function showHero() {
  const image = document.createElement("img");
  image.src = "hero.webp";
  image.alt = "Two kayaks on a lake at dawn";
  document.querySelector("#hero").append(image);
}

async function start() {
  const all = await getJson("/api/trips");

  const trips = [];
  for (const { id } of all) {
    trips.push(await getJson(`/api/trips/${id}`));
  }

  showHero();

  for (const trip of trips) {
    tripList.append(tripCard(trip));
  }
  document.querySelector("#count").textContent = `${trips.length} trips to choose from`;
}

start();
