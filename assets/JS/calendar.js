const calendarDays = document.getElementById("calendar-days");
const monthYear = document.getElementById("month-year");
const selectedDateLabel = document.getElementById("selected-date");
const timeSlots = document.getElementById("time-slots");
const bookButton = document.getElementById("book-button");
const bookingStatus = document.getElementById("booking-status");

const TIMEZONE = "Europe/Stockholm";

const todayParts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
        timeZone: TIMEZONE,
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
    })
    .formatToParts(new Date())
    .map(part => [part.type, part.value])
);

const today = new Date(
    Number(todayParts.year),
    Number(todayParts.month) - 1,
    Number(todayParts.day)
);

let currentMonth = today.getMonth();
let currentYear = today.getFullYear();

let selectedDate = null;
let selectedTime = null;

// Temporary demonstration times.
// Google Calendar will supply real availability later.
const demoTimes = [
    "09:00",
    "10:30",
    "12:00",
    "13:30",
    "15:00",
    "16:30",
    "18:00"
];

function renderCalendar() {
    calendarDays.innerHTML = "";

    const firstDay = new Date(currentYear, currentMonth, 1);
    const totalDays = new Date(
        currentYear,
        currentMonth + 1,
        0
    ).getDate();

    const offset = (firstDay.getDay() + 6) % 7;

    monthYear.textContent = firstDay.toLocaleDateString("en-GB", {
        month: "long",
        year: "numeric"
    });

    for (let i = 0; i < offset; i++) {
        calendarDays.appendChild(document.createElement("span"));
    }

    for (let day = 1; day <= totalDays; day++) {
        const date = new Date(currentYear, currentMonth, day);
        const button = document.createElement("button");

        button.textContent = day;
        button.className = "calendar-day";
        button.disabled = date < today;

        if (date.getTime() === today.getTime()) {
            button.classList.add("today");
        }

        if (
            selectedDate &&
            date.getTime() === selectedDate.getTime()
        ) {
            button.classList.add("selected");
        }

        button.addEventListener("click", () => selectDate(date));

        calendarDays.appendChild(button);
    }

    document.getElementById("prev-month").disabled =
        currentYear === today.getFullYear() &&
        currentMonth === today.getMonth();
}

function selectDate(date) {
    selectedDate = date;
    selectedTime = null;

    selectedDateLabel.textContent = date.toLocaleDateString("en-GB", {
        weekday: "long",
        day: "numeric",
        month: "long"
    });

    bookButton.disabled = true;
    bookingStatus.textContent = "";

    renderCalendar();
    renderTimeSlots();
}

function renderTimeSlots() {
    timeSlots.innerHTML = "";

    demoTimes.forEach(time => {
        const button = document.createElement("button");

        button.textContent = time;
        button.className = "time-slot";

        button.addEventListener("click", () => {
            selectedTime = time;

            document.querySelectorAll(".time-slot").forEach(slot => {
                slot.classList.remove("selected");
            });

            button.classList.add("selected");
            bookButton.disabled = false;
            bookingStatus.textContent = "";
        });

        timeSlots.appendChild(button);
    });
}

function changeMonth(direction) {
    const next = new Date(
        currentYear,
        currentMonth + direction,
        1
    );

    currentMonth = next.getMonth();
    currentYear = next.getFullYear();

    renderCalendar();
}

document.getElementById("prev-month").addEventListener("click", () => {
    changeMonth(-1);
});

document.getElementById("next-month").addEventListener("click", () => {
    changeMonth(1);
});

bookButton.addEventListener("click", () => {
    if (!selectedDate || !selectedTime) return;

    bookingStatus.textContent =
        `Selected: ${selectedDate.toLocaleDateString("en-GB")} ` +
        `at ${selectedTime}. Demo only — no reservation has been made.`;
});

renderCalendar();