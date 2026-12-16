(() => {
    'use strict';
    const form = document.getElementById('payment-form');
    if (!form) return;
    const secretNode = document.getElementById('id_client_secret');
    const keyNode = document.getElementById('id_stripe_public_key');
    if (!secretNode || !keyNode) return;
    const clientSecret = JSON.parse(secretNode.textContent);
    const stripe = Stripe(JSON.parse(keyNode.textContent));
    const card = stripe.elements().create('card', {style: {base: {fontSize: '16px', color: '#171717'}}});
    card.mount('#card-element');
    const error = document.getElementById('card-errors');
    const submit = document.getElementById('submit-button');
    const loading = document.getElementById('loading-overlay');
    let busy = false;

    function unlock(message) {
        busy = false;
        card.update({disabled: false});
        submit.disabled = false;
        if (loading) loading.style.display = 'none';
        error.textContent = message || '';
    }
    card.on('change', event => { if (!busy) error.textContent = event.error ? event.error.message : ''; });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy || !form.reportValidity()) return;
        busy = true;
        submit.disabled = true;
        card.update({disabled: true});
        error.textContent = '';
        if (loading) loading.style.display = 'flex';
        const data = new FormData(form);
        data.set('save_info', String(!!document.getElementById('id-save-info')?.checked));
        try {
            const response = await fetch(form.dataset.cacheUrl, {method: 'POST', body: data, credentials: 'same-origin'});
            const prepared = await response.json();
            if (!response.ok) return unlock(prepared.error || 'Unable to prepare your order.');
            const value = name => String(data.get(name) || '').trim();
            const address = {line1: value('street_address1'), line2: value('street_address2'),
                city: value('town_or_city'), country: value('country'), postal_code: value('postcode')};
            const result = await stripe.confirmCardPayment(clientSecret, {
                payment_method: {card: card, billing_details: {name: value('full_name'),
                    phone: value('phone_number'), email: value('email'), address: address}},
                shipping: {name: value('full_name'), phone: value('phone_number'), address: address}
            });
            if (result.error) return unlock(result.error.message);
            if (result.paymentIntent && ['succeeded', 'processing'].includes(result.paymentIntent.status)) {
                HTMLFormElement.prototype.submit.call(form);
            } else {
                unlock('Payment is not complete. Please check the status before trying again.');
            }
        } catch (exception) {
            unlock('Unable to verify checkout. If your card was charged, contact the shop before retrying.');
        }
    });
})();
