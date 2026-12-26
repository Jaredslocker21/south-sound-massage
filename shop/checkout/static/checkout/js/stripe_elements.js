(() => {
    'use strict';
    const form = document.getElementById('payment-form');
    const secretNode = document.getElementById('id_client_secret');
    const keyNode = document.getElementById('id_stripe_public_key');
    if (!form || !secretNode || !keyNode) return;

    const error = document.getElementById('card-errors');
    const submit = document.getElementById('submit-button');
    const loading = document.getElementById('loading-overlay');
    const clientSecret = JSON.parse(secretNode.textContent);
    let stripe, elements, payment, ready = false, busy = false;

    // Stripe, not our app, collects and validates the payment credentials.
    try {
        stripe = Stripe(JSON.parse(keyNode.textContent));
        elements = stripe.elements({clientSecret, appearance: {
            theme: 'stripe', variables: {colorPrimary: '#651d4d', colorText: '#171717', borderRadius: '7px', fontSizeBase: '16px'}
        }});
        payment = elements.create('payment', {
            layout: 'accordion',
            fields: {billingDetails: {name: 'never', email: 'never', phone: 'never'}}
        });
        payment.on('ready', () => { ready = true; if (!busy) submit.disabled = false; });
        payment.on('loaderror', () => { ready = false; submit.disabled = true; error.textContent = 'Payment form unavailable. Refresh checkout and try again.'; });
        payment.mount('#payment-element');
    } catch (exception) {
        error.textContent = 'Payment form unavailable. Reload checkout or contact the shop.';
        return;
    }

    function setBusy(value, message = '') {
        busy = value;
        submit.disabled = value || !ready;
        if (loading) loading.style.display = value ? 'flex' : 'none';
        error.textContent = message;
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy || !ready || !form.reportValidity()) return;
        setBusy(true);
        const data = new FormData(form);
        data.set('save_info', String(!!document.getElementById('id-save-info')?.checked));
        const value = name => String(data.get(name) || '').trim();

        try {
            // Validate method details before recording an order. The server
            // then snapshots the trusted cart before Stripe is confirmed.
            const validation = await elements.submit();
            if (validation.error) return setBusy(false, validation.error.message);
            const response = await fetch(form.dataset.cacheUrl, {method: 'POST', body: data, credentials: 'same-origin'});
            const prepared = await response.json();
            if (!response.ok) return setBusy(false, prepared.error || 'Unable to prepare your order.');
            const returnUrl = new URL(prepared.return_url, window.location.origin);
            if (returnUrl.origin !== window.location.origin) throw new Error('Invalid return URL');

            const billing = {name: value('full_name'), email: value('email'), phone: value('phone_number')};
            const params = {return_url: returnUrl.href, payment_method_data: {billing_details: billing}};
            if (form.dataset.shipping === 'true') {
                // The delivery address is distinct from the billing address;
                // Stripe requests the latter itself when a method needs it.
                params.shipping = {name: value('full_name'), phone: value('phone_number'), address: {
                    line1: value('street_address1'), line2: value('street_address2'), city: value('town_or_city'),
                    country: value('country'), postal_code: value('postcode')
                }};
            }
            const result = await stripe.confirmPayment({elements, confirmParams: params, redirect: 'if_required'});
            if (result.error) return setBusy(false, result.error.message);
            // For methods that do not need a redirect, the server verifies the
            // stored PaymentIntent as well. Stripe redirects other methods.
            window.location.assign(returnUrl.href);
        } catch (exception) {
            // A network failure might happen after confirmation; never tell a
            // potentially charged customer to pay a second time blindly.
            setBusy(false, 'Unable to verify checkout. If charged, contact the shop before retrying.');
        }
    });
})();
