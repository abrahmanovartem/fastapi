// Вызовы API из страниц интерфейса.
async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch (e) { /* пустой ответ */ }
  if (!res.ok) {
    const detail = data && data.detail ? data.detail : res.status;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function showError(err) {
  let box = document.getElementById("error");
  if (!box) {
    box = document.createElement("div");
    box.id = "error";
    box.className = "notice n-error";
    document.querySelector(".page").prepend(box);
  }
  box.textContent = err.message || String(err);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function run(fn) {
  try { await fn(); } catch (e) { showError(e); }
}

// вход
const loginForm = document.getElementById("login-form");
if (loginForm) {
  loginForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      await api("POST", "/api/auth/login", {
        email: loginForm.email.value,
        password: loginForm.password.value,
      });
      location.href = "/";
    });
  });
}

// выход
const logoutLink = document.getElementById("logout");
if (logoutLink) {
  logoutLink.addEventListener("click", (e) => {
    e.preventDefault();
    run(async () => { await api("POST", "/api/auth/logout"); location.href = "/login"; });
  });
}

// бронирование поездки
document.querySelectorAll("[data-book]").forEach((btn) => {
  btn.addEventListener("click", () => {
    run(async () => {
      await api("POST", "/api/bookings/", { trip_id: Number(btn.dataset.book), seats: 1 });
      location.href = "/bookings";
    });
  });
});

// отмена брони
document.querySelectorAll("[data-cancel]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (!confirm("Отменить бронь?")) return;
    run(async () => {
      await api("PATCH", `/api/bookings/${btn.dataset.cancel}/cancel`);
      location.reload();
    });
  });
});

// оплата брони (учебный шлюз: создание платежа и успешный callback)
document.querySelectorAll("[data-pay]").forEach((btn) => {
  btn.addEventListener("click", () => {
    run(async () => {
      const payment = await api("POST", "/api/payments/", { booking_id: Number(btn.dataset.pay) });
      await api("POST", "/api/payments/callback", {
        event_id: "ui-" + payment.gateway_id,
        gateway_id: payment.gateway_id,
        result: "success",
      });
      location.reload();
    });
  });
});

// публикация поездки
const tripForm = document.getElementById("trip-form");
if (tripForm) {
  tripForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      await api("POST", "/api/trips/", {
        from_city: tripForm.from_city.value,
        to_city: tripForm.to_city.value,
        departure_at: tripForm.departure_at.value,
        seats_total: Number(tripForm.seats_total.value),
        price: Number(tripForm.price.value),
        distance_km: Number(tripForm.distance_km.value || 0),
        waypoints: tripForm.waypoints.value,
      });
      location.reload();
    });
  });
  const calc = document.getElementById("calc-route");
  if (calc) {
    calc.addEventListener("click", () => {
      run(async () => {
        const r = await api("POST", "/api/trips/route", {
          from_city: tripForm.from_city.value,
          to_city: tripForm.to_city.value,
        });
        tripForm.distance_km.value = r.distance_km;
        tripForm.waypoints.value = r.waypoints || "";
      });
    });
  }
}

// водитель: подтвердить бронь пассажира
document.querySelectorAll("[data-confirm-booking]").forEach((btn) => {
  btn.addEventListener("click", () => {
    run(async () => {
      await api("PATCH", `/api/bookings/${btn.dataset.confirmBooking}/status`, { status: "confirmed" });
      location.reload();
    });
  });
});

// водитель: завершить оплаченную бронь
document.querySelectorAll("[data-complete-booking]").forEach((btn) => {
  btn.addEventListener("click", () => {
    run(async () => {
      await api("PATCH", `/api/bookings/${btn.dataset.completeBooking}/status`, { status: "completed" });
      location.reload();
    });
  });
});

// отзыв после завершённой поездки
document.querySelectorAll("[data-review-form]").forEach((form) => {
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      await api("POST", "/api/reviews/", {
        booking_id: Number(form.dataset.booking),
        rating: Number(form.rating.value),
        text: form.text.value,
      });
      location.reload();
    });
  });
});

// отмена поездки водителем
document.querySelectorAll("[data-cancel-trip]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (!confirm("Отменить поездку?")) return;
    run(async () => {
      await api("POST", `/api/trips/${btn.dataset.cancelTrip}/cancel`);
      location.reload();
    });
  });
});

// админ: блокировка пользователя
document.querySelectorAll("[data-block]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.block;
    const status = btn.dataset.next;
    run(async () => {
      await api("PATCH", `/api/admin/users/${target}/status`, { status });
      location.reload();
    });
  });
});

// админ: верификация документа
document.querySelectorAll("[data-verify]").forEach((btn) => {
  btn.addEventListener("click", () => {
    run(async () => {
      await api("PATCH", `/api/admin/documents/${btn.dataset.verify}`, {
        status: btn.dataset.status,
        comment: btn.dataset.status === "approved" ? "Документы проверены" : "Документы отклонены",
      });
      location.reload();
    });
  });
});

// регистрация
const registerForm = document.getElementById("register-form");
if (registerForm) {
  registerForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      const email = registerForm.email.value.trim();
      const password = registerForm.password.value;
      await api("POST", "/api/auth/register", {
        email,
        password,
        full_name: registerForm.full_name.value.trim(),
        phone: registerForm.phone.value.trim(),
        role: registerForm.role.value,
      });
      await api("POST", "/api/auth/login", { email, password });
      location.href = "/profile";
    });
  });
}

// изменение профиля
const profileForm = document.getElementById("profile-form");
if (profileForm) {
  profileForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      const id = profileForm.dataset.userId;
      const payload = { full_name: profileForm.full_name.value.trim() };
      payload.phone = profileForm.phone.value.trim();
      await api("PATCH", `/api/users/${id}`, payload);
      location.reload();
    });
  });
}

// подача документов водителя
const docsForm = document.getElementById("docs-form");
if (docsForm) {
  docsForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      const id = docsForm.dataset.userId;
      await api("POST", `/api/users/${id}/documents`, {
        passport: docsForm.passport.value.trim(),
        license_no: docsForm.license_no.value.trim(),
        car_model: docsForm.car_model.value.trim(),
        car_plate: docsForm.car_plate.value.trim(),
      });
      location.reload();
    });
  });
}
