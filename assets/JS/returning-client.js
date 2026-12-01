/**
 * SOUTH SOUND MASSAGE
 * Returning client booking requests
 */

"use strict";

(() => {

    const API_URL =
        "https://script.google.com/macros/s/AKfycbwLBAsqouVVV08l79aKxUJMWz0X1tCxKonPdtMqG_XMgyIblfzxhvfNDvdHgnh093ylvA/exec";

    const form = document.getElementById("returningClientForm");
    const emailInput = document.getElementById("returningEmail");
    const submitButton = document.getElementById("returningSubmitBtn");
    const status = document.getElementById("returningStatus");

    if (!form || !emailInput || !submitButton || !status) {
        return;
    }

    let submitting = false;

    form.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (submitting) return;

        const email = emailInput.value.trim();

        if (!email || !emailInput.checkValidity()) {

            status.textContent =
                "Please enter a valid email address.";

            return;
        }

        submitting = true;
        submitButton.disabled = true;

        submitButton.textContent = "Sending...";

        status.textContent = "";

        const controller = new AbortController();

        const timeout = setTimeout(() => {
            controller.abort();
        }, 45000);

        try {

            const response = await fetch(API_URL, {

                method: "POST",

                body: new URLSearchParams({
                    action: "returning_client",
                    email: email,
                    website: form.elements.website.value
                }),

                redirect: "follow",

                credentials: "omit",

                signal: controller.signal

            });

            if (!response.ok) {
                throw new Error("Request failed.");
            }

            const result = await response.json();

            if (!result.ok) {
                throw new Error("Request failed.");
            }

            status.textContent =
                "If your email address is registered with South Sound Massage, you will receive a new personal booking link shortly.";

            form.reset();

        } catch (error) {

            status.textContent =
                "Unable to complete your request. Please try again later.";

        } finally {

            clearTimeout(timeout);

            submitting = false;

            submitButton.disabled = false;

            submitButton.textContent =
                "Send me a booking link";

        }

    });

})();