document.addEventListener('DOMContentLoaded', () => {
  // Pesan status dapat ditutup tanpa dialog browser.
  document.querySelectorAll('.flash-close').forEach((button) => {
    button.addEventListener('click', () => button.closest('.flash-message')?.remove());
  });

  // Konfirmasi hapus menggunakan dialog di dalam halaman, bukan window.confirm().
  const overlay = document.querySelector('#confirm-overlay');
  const confirmMessage = document.querySelector('#confirm-message');
  const acceptButton = document.querySelector('#confirm-accept');
  const cancelButton = document.querySelector('#confirm-cancel');
  let pendingForm = null;
  if (overlay && acceptButton && cancelButton) {
    document.addEventListener('submit', (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement) || !form.dataset.confirm) return;
      if (form.dataset.confirmed === 'yes') {
        delete form.dataset.confirmed;
        return;
      }
      event.preventDefault();
      pendingForm = form;
      confirmMessage.textContent = form.dataset.confirm;
      overlay.hidden = false;
      acceptButton.focus();
    });
    cancelButton.addEventListener('click', () => {
      pendingForm = null;
      overlay.hidden = true;
    });
    acceptButton.addEventListener('click', () => {
      if (!pendingForm) return;
      const formToSubmit = pendingForm;
      pendingForm = null;
      overlay.hidden = true;
      formToSubmit.dataset.confirmed = 'yes';
      formToSubmit.requestSubmit();
    });
    overlay.addEventListener('click', (event) => {
      if (event.target === overlay) {
        pendingForm = null;
        overlay.hidden = true;
      }
    });
  }

  // Logika keranjang kasir.
  const checkoutForm = document.querySelector('#checkout-form');
  if (!checkoutForm) return;

  const cartList = document.querySelector('#cart-items');
  const totalElement = document.querySelector('#cart-total');
  const countElement = document.querySelector('#cart-count');
  const changeElement = document.querySelector('#change-total');
  const dataElement = document.querySelector('#cart-data');
  const paymentInput = document.querySelector('#payment');
  const feedback = document.querySelector('#checkout-feedback');
  const checkoutButton = document.querySelector('#checkout-button');
  const cart = new Map();
  const money = (amount) => `Rp${Number(amount || 0).toLocaleString('id-ID')}`;

  const makeElement = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };

  function drawCart() {
    cartList.replaceChildren();
    let total = 0;
    let count = 0;

    cart.forEach((item) => {
      total += item.price * item.qty;
      count += item.qty;

      const row = makeElement('div', 'cart-line');
      const info = makeElement('div', 'cart-line-info');
      info.append(
        makeElement('strong', '', item.name),
        makeElement('small', '', `${money(item.price)} × ${item.qty} · ${money(item.price * item.qty)}`)
      );

      const controls = makeElement('div', 'quantity-control');
      const minus = makeElement('button', '', '−');
      minus.type = 'button';
      minus.setAttribute('aria-label', `Kurangi ${item.name}`);
      minus.dataset.action = 'minus';
      minus.dataset.id = item.id;
      const quantity = makeElement('span', '', String(item.qty));
      const plus = makeElement('button', '', '+');
      plus.type = 'button';
      plus.setAttribute('aria-label', `Tambah ${item.name}`);
      plus.dataset.action = 'plus';
      plus.dataset.id = item.id;
      plus.disabled = item.qty >= item.stock;
      controls.append(minus, quantity, plus);
      row.append(info, controls);
      cartList.append(row);
    });

    if (cart.size === 0) {
      const empty = makeElement('div', 'cart-empty');
      empty.append(
        makeElement('span', '', '▤'),
        makeElement('strong', '', 'Keranjang masih kosong'),
        makeElement('small', '', 'Pilih produk untuk memulai transaksi.')
      );
      cartList.append(empty);
    }

    const paid = Number(paymentInput.value || 0);
    totalElement.textContent = money(total);
    countElement.textContent = `${count} item dipilih`;
    changeElement.textContent = money(Math.max(0, paid - total));
    dataElement.value = Array.from(cart.values()).map((item) => `${item.id}:${item.qty}`).join(',');
    checkoutButton.disabled = cart.size === 0;
    feedback.hidden = true;
  }

  document.querySelectorAll('.product-choice').forEach((button) => {
    button.addEventListener('click', () => {
      const id = button.dataset.id;
      const current = cart.get(id);
      const stock = Number(button.dataset.stock);
      if (current && current.qty >= stock) {
        feedback.textContent = `Stok ${button.dataset.name} hanya ${stock} unit.`;
        feedback.hidden = false;
        return;
      }
      if (current) current.qty += 1;
      else {
        cart.set(id, {
          id,
          name: button.dataset.name,
          price: Number(button.dataset.price),
          stock,
          qty: 1,
        });
      }
      drawCart();
    });
  });

  cartList.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const item = cart.get(button.dataset.id);
    if (!item) return;
    if (button.dataset.action === 'plus' && item.qty < item.stock) item.qty += 1;
    if (button.dataset.action === 'minus') {
      item.qty -= 1;
      if (item.qty <= 0) cart.delete(item.id);
    }
    drawCart();
  });

  paymentInput.addEventListener('input', drawCart);
  checkoutForm.addEventListener('submit', (event) => {
    let total = 0;
    cart.forEach((item) => { total += item.price * item.qty; });
    const paid = Number(paymentInput.value || 0);
    if (cart.size === 0) {
      event.preventDefault();
      feedback.textContent = 'Keranjang masih kosong.';
      feedback.hidden = false;
    } else if (!Number.isFinite(paid) || paid < total) {
      event.preventDefault();
      feedback.textContent = 'Jumlah pembayaran belum mencukupi total transaksi.';
      feedback.hidden = false;
      paymentInput.focus();
    }
  });

  drawCart();
});
