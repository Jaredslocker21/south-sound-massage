/**
 * SOUTH SOUND MASSAGE
 * Returning customer booking link
 */

"use strict";

document.addEventListener("DOMContentLoaded", () => {

    const form = document.getElementById("returningClientForm");
    const emailInput = document.getElementById("returningEmail");
    const submitButton = document.getElementById("returningSubmitBtn");
    const statusElement = document.getElementById("returningStatus");

    if (!form || !emailInput || !submitButton || !statusElement) {
        return;
    }

    const ENDPOINT =
        "https://script.google.com/macros/s/AKfycbwLBAsqouVVV08l79aKxUJMWz0X1tCxKonPdtMqG_XMgyIblfzxhvfNDvdHgnh093ylvA/exec";

    const COOLDOWN_MS = 60000;

    let isSending = false;
    let lastSentAt = 0;

    function setStatus(message, success = false) {

        statusElement.textContent = message;

        statusElement.classList.toggle("is-ok", success);
        statusElement.classList.toggle("is-bad", !success);

    }

    form.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (isSending) return;

        if (Date.now() - lastSentAt < COOLDOWN_MS) {

            setStatus("Please wait one minute before requesting another link.");

            return;
        }

        const formData = new FormData(form);

        const email = String(
            formData.get("email") || ""
        ).trim();

        const website = String(
            formData.get("website") || ""
        ).trim();

        if (website) return;

        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/i;

        if (!emailRegex.test(email)) {

            setStatus("Please enter a valid email address.");

            return;
        }

        isSending = true;

        submitButton.disabled = true;

        submitButton.textContent = "Sending...";

        setStatus("Requesting your booking link...", true);

        const payload = new URLSearchParams();

        payload.append("action", "request_booking_link");
        payload.append("email", email);
        payload.append("website", website);
        payload.append("source", "returning-client");

        try {

            const response = await fetch(ENDPOINT, {
                method: "POST",
                body: payload,
                redirect: "follow",
                credentials: "omit"
            });

            if (!response.ok) {

                throw new Error(
                    "HTTP " + response.status
                );
            }

            const result = await response.json();

            if (result.ok !== true) {

                throw new Error(
                    result.error || "Request failed."
                );
            }

            lastSentAt = Date.now();

            setStatus(
                "If your email address is registered, you will receive a personal booking link shortly.",
                true
            );

            form.reset();

        } catch (error) {

            console.error(
                "Returning customer request failed:",
                error
            );

            setStatus(
                "Unable to complete your request. Please try again later."
            );

        } finally {

            isSending = false;

            submitButton.disabled = false;

            submitButton.textContent =
                "Send me a booking link";

        }

    });

});