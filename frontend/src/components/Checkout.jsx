import React, { useState, useEffect } from 'react';
import {
  Container,
  Paper,
  Typography,
  Box,
  Button,
  Stepper,
  Step,
  StepLabel,
  Alert,
  CircularProgress,
  Divider,
  Stack,
  TextField,
  FormControl,
  FormLabel,
  RadioGroup,
  FormControlLabel,
  Radio,
  Checkbox,
  Card,
  CardContent,
  Avatar
} from '@mui/material';
import logoImage from '../assets/uzima-mark.svg';
import {
  ShoppingCart as CartIcon,
  Payment as PaymentIcon,
  CheckCircle as CheckIcon
} from '@mui/icons-material';
import { useCartOperations, useCartFormatting } from '../hooks/useCart';
import { SquarePaymentForm } from './SquarePaymentForm';
import { api } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { useArtwork } from '../contexts/ArtworkContext';
import { useNavigate } from 'react-router-dom';

const steps = ['Cart Review', 'Shipping & Billing', 'Payment', 'Confirmation'];

export function Checkout() {
  const { isAuthenticated, user } = useAuth();
  const { artworkFile, clearArtwork } = useArtwork();
  const navigate = useNavigate();
  
  const {
    cart,
    loading,
    error,
    selectedShipping,
    shippingOptions,
    setSelectedShipping,
    calculateShippingOptions,
    clearCartAfterCheckout,
    getCartStats
  } = useCartOperations();

  const { formatPrice, formatCartTotals } = useCartFormatting();

  const [activeStep, setActiveStep] = useState(0);
  const [checkoutData, setCheckoutData] = useState({
    shippingAddress: {
      street: '',
      city: '',
      state: '',
      zip_code: '',
      country: 'US',
      apt: ''
    },
    billingAddress: {
      street: '',
      city: '',
      state: '',
      zip_code: '',
      country: 'US',
      apt: ''
    },
    customerInfo: {
      email: '',
      first_name: '',
      last_name: '',
      phone: ''
    },
    useSameAddress: true
  });

  // Populate addresses from user data when component mounts
  useEffect(() => {
    if (user) {
      // Get shipping address (default to shipping_address if available, fallback to address)
      const userShippingAddress = user.shipping_address || user.address || {};
      
      // Get billing address
      const userBillingAddress = user.billing_address || {};
      
      setCheckoutData(prev => ({
        ...prev,
        shippingAddress: {
          street: userShippingAddress.street || '',
          city: userShippingAddress.city || '',
          state: userShippingAddress.state || '',
          zip_code: userShippingAddress.zip_code || '',
          country: userShippingAddress.country || 'US',
          apt: userShippingAddress.apt || ''
        },
        billingAddress: userBillingAddress.street ? {
          street: userBillingAddress.street || '',
          city: userBillingAddress.city || '',
          state: userBillingAddress.state || '',
          zip_code: userBillingAddress.zip_code || '',
          country: userBillingAddress.country || 'US',
          apt: userBillingAddress.apt || ''
        } : {
          street: userShippingAddress.street || '',
          city: userShippingAddress.city || '',
          state: userShippingAddress.state || '',
          zip_code: userShippingAddress.zip_code || '',
          country: userShippingAddress.country || 'US',
          apt: userShippingAddress.apt || ''
        },
        customerInfo: {
          email: user.email || '',
          first_name: user.first_name || '',
          last_name: user.last_name || '',
          phone: user.phone || ''
        }
      }));
    }
  }, [user]);
  const [orderResult, setOrderResult] = useState(null);
  const [confirmedItems, setConfirmedItems] = useState([]);
  const [processingOrder, setProcessingOrder] = useState(false);
  const [checkoutStepError, setCheckoutStepError] = useState(null);
  const [calculatingShipping, setCalculatingShipping] = useState(false);
  // The address the shown shipping options were quoted for; options are stale once it changes.
  const [quotedAddress, setQuotedAddress] = useState(null);

  const cartStats = getCartStats();

  const getCheckoutSessionId = () => {
    const existingSessionId =
      cart.session_id ||
      sessionStorage.getItem('cart_session_id') ||
      localStorage.getItem('cart_session_id');
    if (existingSessionId) {
      sessionStorage.setItem('cart_session_id', existingSessionId);
      localStorage.setItem('cart_session_id', existingSessionId);
      return existingSessionId;
    }

    const generatedSessionId = `session_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    sessionStorage.setItem('cart_session_id', generatedSessionId);
    localStorage.setItem('cart_session_id', generatedSessionId);
    return generatedSessionId;
  };
  
  useEffect(() => {
    // Wait for authentication
    if (!isAuthenticated) {
      return;
    }
    
    // Wait for cart to finish loading (check if cart has an ID or if items array is defined)
    if (loading) {
      return;
    }
    
    // If cart has no ID yet and is still empty, it means it hasn't loaded yet
    if (!cart.id && cartStats.isEmpty) {
      return;
    }
    
    // Only redirect if cart is truly empty AND has been loaded (has an ID)
    if (cart.id && cartStats.isEmpty) {
      navigate('/cart');
    }
  }, [cartStats.isEmpty, loading, isAuthenticated, cartStats.itemCount, cart.items, cart.id, navigate]);

  const handleNext = () => {
    setActiveStep((prevActiveStep) => prevActiveStep + 1);
  };

  const handleBack = () => {
    setActiveStep((prevActiveStep) => prevActiveStep - 1);
  };

  const handleInputChange = (section, field, value) => {
    setCheckoutData(prev => ({
      ...prev,
      [section]: {
        ...prev[section],
        [field]: value
      }
    }));
  };

  const handleSameAddressChange = (event) => {
    const useSameAddress = event.target.checked;
    setCheckoutData(prev => ({
      ...prev,
      useSameAddress,
      billingAddress: useSameAddress ? { ...prev.shippingAddress } : prev.billingAddress
    }));
  };

  const addressKey = JSON.stringify(checkoutData.shippingAddress);
  const shippingQuoteIsCurrent = quotedAddress === addressKey && shippingOptions.length > 0;

  const handleCalculateShipping = async () => {
    setCheckoutStepError(null);

    for (const field of ['street', 'city', 'state', 'zip_code', 'country']) {
      if (!String(checkoutData.shippingAddress[field] || '').trim()) {
        setCheckoutStepError('Please complete your shipping address to see shipping options.');
        return;
      }
    }

    setCalculatingShipping(true);
    const result = await calculateShippingOptions(checkoutData.shippingAddress);
    setCalculatingShipping(false);
    if (result.success) {
      setQuotedAddress(addressKey);
    } else {
      setQuotedAddress(null);
      setCheckoutStepError(result.error || 'Unable to calculate shipping. Please review your address and try again.');
    }
  };

  const handleCreateOrder = async (paymentData) => {
    try {
      setProcessingOrder(true);

      // Validate required fields
      const requiredCustomerFields = ['email', 'first_name', 'last_name'];
      for (const field of requiredCustomerFields) {
        if (!checkoutData.customerInfo[field] || checkoutData.customerInfo[field].trim() === '') {
          throw new Error(`Please fill in your ${field.replace('_', ' ')} before proceeding`);
        }
      }

      const requiredAddressFields = ['street', 'city', 'state', 'zip_code', 'country'];
      for (const field of requiredAddressFields) {
        if (!checkoutData.shippingAddress[field] || checkoutData.shippingAddress[field].trim() === '') {
          throw new Error(`Please complete your shipping address (${field})`);
        }
      }

      // Get session ID for the cart
      const sessionId = getCheckoutSessionId();
      
      // Create order
      const orderResponse = await api.post(`/orders/?session_id=${sessionId}`, {
        customer_info: checkoutData.customerInfo,
        shipping_address: checkoutData.shippingAddress,
        billing_address: checkoutData.useSameAddress ?
          checkoutData.shippingAddress :
          checkoutData.billingAddress,
        selected_shipping: selectedShipping || null,
      });

      const orderData = orderResponse.data;

      // Process payment
      const paymentResponse = await api.post(`/orders/${orderData.id}/payment`, {
        source_id: paymentData.sourceId,
        payment_method: 'card'
      });

      const paymentResult = paymentResponse.data;

      if (paymentResult.success) {
        // Upload artwork file if the customer attached one.
        if (artworkFile) {
          try {
            const formData = new FormData();
            formData.append('file', artworkFile);
            await api.post(`/orders/${orderData.id}/artwork`, formData, {
              headers: { 'Content-Type': 'multipart/form-data' },
            });
          } catch (uploadErr) {
            // Non-fatal: order succeeded; artwork can be requested manually.
            console.error('Artwork upload failed:', uploadErr);
          }
          clearArtwork();
        }

        // Snapshot items before clearing so ConfirmationStep can show them.
        setConfirmedItems(cart.items || []);
        // create_order_from_cart already clears the persisted cart in the
        // order transaction. Reset only the browser state here.
        clearCartAfterCheckout();
        setOrderResult(paymentResult);
        setActiveStep(3); // Go to confirmation
      } else {
        throw new Error(paymentResult.error);
      }
    } catch (error) {
      const errorMessage = error.response?.data?.error || error.message || 'Failed to process order';
      alert('Failed to process order: ' + errorMessage);
    } finally {
      setProcessingOrder(false);
    }
  };

  const renderStepContent = (step) => {
    switch (step) {
      case 0:
        return <CartReviewStep cart={cart} />;
      case 1:
        return (
          <ShippingBillingStep
            checkoutData={checkoutData}
            onInputChange={handleInputChange}
            onSameAddressChange={handleSameAddressChange}
            selectedShipping={selectedShipping}
            shippingOptions={shippingQuoteIsCurrent ? shippingOptions : []}
            onSelectShipping={setSelectedShipping}
            calculating={calculatingShipping}
            quoteIsStale={!shippingQuoteIsCurrent && quotedAddress !== null}
          />
        );
      case 2:
        return (
          <PaymentStep
            amountCents={Math.max(0, Math.round((Number(cartStats.total) || 0) * 100))}
            selectedShipping={selectedShipping}
            checkoutData={checkoutData}
            onCreateOrder={handleCreateOrder}
            processing={processingOrder}
          />
        );
      case 3:
        return <ConfirmationStep orderResult={orderResult} confirmedItems={confirmedItems} />;
      default:
        return null;
    }
  };

  if (loading) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
          <CircularProgress size={60} />
          <Typography variant="h6" sx={{ ml: 2 }}>
            Loading checkout...
          </Typography>
        </Box>
      </Container>
    );
  }

  // Check authentication — redirect immediately if not logged in
  if (!isAuthenticated) {
    navigate('/login');
    return null;
  }

  if (error) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Alert severity="error">
          {error}
        </Alert>
      </Container>
    );
  }

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      <Typography variant="h4" component="h1" gutterBottom>
        Checkout
      </Typography>

      <Stepper activeStep={activeStep} sx={{ mb: 4 }}>
        {steps.map((label) => (
          <Step key={label}>
            <StepLabel>{label}</StepLabel>
          </Step>
        ))}
      </Stepper>

      <Paper elevation={2} sx={{ p: 4 }}>
        {checkoutStepError && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {checkoutStepError}
          </Alert>
        )}
        {renderStepContent(activeStep)}
      </Paper>

      <Box sx={{ display: 'flex', flexDirection: 'row', pt: 2 }}>
        <Button
          color="inherit"
          disabled={activeStep === 0}
          onClick={handleBack}
          sx={{ mr: 1 }}
        >
          Back
        </Button>
        <Box sx={{ flex: '1 1 auto' }} />
        
        {activeStep === 0 && (
          <Button onClick={handleNext}>
            Continue to Shipping
          </Button>
        )}
        
        {activeStep === 1 && !shippingQuoteIsCurrent && (
          <Button
            variant="contained"
            onClick={handleCalculateShipping}
            disabled={calculatingShipping}
            startIcon={calculatingShipping ? <CircularProgress size={18} color="inherit" /> : null}
          >
            {calculatingShipping ? 'Getting shipping rates...' : 'Get Shipping Options'}
          </Button>
        )}

        {activeStep === 1 && shippingQuoteIsCurrent && (
          <Button variant="contained" onClick={handleNext} disabled={!selectedShipping}>
            Continue to Payment
          </Button>
        )}
      </Box>
    </Container>
  );
}

// Step Components
function CartReviewStep({ cart }) {
  const { formatCartTotals, formatPrice } = useCartFormatting();
  const totals = formatCartTotals();

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Review Your Order
      </Typography>
      
      <Stack spacing={2}>
        {cart.items.map((item) => (
          <Box key={item.id} display="flex" justifyContent="space-between" alignItems="center">
            <Box>
              <Typography variant="body1">{item.product_name}</Typography>
              <Typography variant="body2" color="text.secondary">
                {item.package_info?.size_name ? `Size: ${item.package_info.size_name} · ` : ''}Qty: {item.quantity}
              </Typography>
            </Box>
            <Typography variant="body1">
              {formatPrice(item.total_price)}
            </Typography>
          </Box>
        ))}
      </Stack>

      <Divider sx={{ my: 2 }} />

      <Stack spacing={1}>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body1">Subtotal</Typography>
          <Typography variant="body1">{totals.subtotal}</Typography>
        </Box>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body1">Shipping</Typography>
          <Typography variant="body1">{totals.shipping}</Typography>
        </Box>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body1">Tax</Typography>
          <Typography variant="body1">{totals.tax}</Typography>
        </Box>
        <Divider sx={{ my: 1 }} />
        <Box display="flex" justifyContent="space-between">
          <Typography variant="h6">Total</Typography>
          <Typography variant="h6" color="primary">
            {totals.total}
          </Typography>
        </Box>
      </Stack>
    </Box>
  );
}

function ShippingBillingStep({ checkoutData, onInputChange, onSameAddressChange, selectedShipping, shippingOptions, onSelectShipping, calculating, quoteIsStale }) {
  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Shipping & Billing Information
      </Typography>

      <Stack spacing={3}>
        {/* Customer Information */}
        <Box>
          <Typography variant="subtitle1" gutterBottom>
            Contact Information
          </Typography>
          <Stack direction="row" spacing={2}>
            <TextField
              label="First Name"
              value={checkoutData.customerInfo.first_name}
              onChange={(e) => onInputChange('customerInfo', 'first_name', e.target.value)}
              required
              fullWidth
            />
            <TextField
              label="Last Name"
              value={checkoutData.customerInfo.last_name}
              onChange={(e) => onInputChange('customerInfo', 'last_name', e.target.value)}
              required
              fullWidth
            />
          </Stack>
          <Stack direction="row" spacing={2} sx={{ mt: 2 }}>
            <TextField
              label="Email"
              type="email"
              value={checkoutData.customerInfo.email}
              onChange={(e) => onInputChange('customerInfo', 'email', e.target.value)}
              required
              fullWidth
            />
            <TextField
              label="Phone"
              value={checkoutData.customerInfo.phone}
              onChange={(e) => onInputChange('customerInfo', 'phone', e.target.value)}
              fullWidth
            />
          </Stack>
        </Box>

        {/* Shipping Address */}
        <Box>
          <Typography variant="subtitle1" gutterBottom>
            Shipping Address
          </Typography>
          <TextField
            label="Street Address"
            value={checkoutData.shippingAddress.street}
            onChange={(e) => onInputChange('shippingAddress', 'street', e.target.value)}
            required
            fullWidth
            sx={{ mb: 2 }}
          />
          <TextField
            label="Apartment/Suite (Optional)"
            value={checkoutData.shippingAddress.apt}
            onChange={(e) => onInputChange('shippingAddress', 'apt', e.target.value)}
            fullWidth
            sx={{ mb: 2 }}
          />
          <Stack direction="row" spacing={2}>
            <TextField
              label="City"
              value={checkoutData.shippingAddress.city}
              onChange={(e) => onInputChange('shippingAddress', 'city', e.target.value)}
              required
              fullWidth
            />
            <TextField
              label="State"
              value={checkoutData.shippingAddress.state}
              onChange={(e) => onInputChange('shippingAddress', 'state', e.target.value)}
              required
              fullWidth
            />
            <TextField
              label="ZIP Code"
              value={checkoutData.shippingAddress.zip_code}
              onChange={(e) => onInputChange('shippingAddress', 'zip_code', e.target.value)}
              required
              fullWidth
            />
          </Stack>
        </Box>

        {/* Billing Address */}
        <Box>
          <FormControlLabel
            control={
              <Checkbox
                checked={checkoutData.useSameAddress}
                onChange={onSameAddressChange}
              />
            }
            label="Use same address for billing"
          />
          {!checkoutData.useSameAddress && (
            <>
              <Typography variant="subtitle1" gutterBottom sx={{ mt: 3 }}>
                Billing Address
              </Typography>
              <TextField
                label="Street Address"
                value={checkoutData.billingAddress.street}
                onChange={(e) => onInputChange('billingAddress', 'street', e.target.value)}
                required={!checkoutData.useSameAddress}
                fullWidth
                sx={{ mb: 2 }}
              />
              <TextField
                label="Apartment/Suite (Optional)"
                value={checkoutData.billingAddress.apt}
                onChange={(e) => onInputChange('billingAddress', 'apt', e.target.value)}
                fullWidth
                sx={{ mb: 2 }}
              />
              <Stack direction="row" spacing={2}>
                <TextField
                  label="City"
                  value={checkoutData.billingAddress.city}
                  onChange={(e) => onInputChange('billingAddress', 'city', e.target.value)}
                  required={!checkoutData.useSameAddress}
                  fullWidth
                />
                <TextField
                  label="State"
                  value={checkoutData.billingAddress.state}
                  onChange={(e) => onInputChange('billingAddress', 'state', e.target.value)}
                  required={!checkoutData.useSameAddress}
                  fullWidth
                />
                <TextField
                  label="ZIP Code"
                  value={checkoutData.billingAddress.zip_code}
                  onChange={(e) => onInputChange('billingAddress', 'zip_code', e.target.value)}
                  required={!checkoutData.useSameAddress}
                  fullWidth
                />
              </Stack>
            </>
          )}
        </Box>

        <Box>
          <Typography variant="h6" gutterBottom>
            Shipping Method
          </Typography>
          {calculating && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
              <CircularProgress size={20} />
              <Typography variant="body2" color="text.secondary">
                Getting live rates from our print partner. This can take a few seconds.
              </Typography>
            </Box>
          )}
          {!calculating && quoteIsStale && (
            <Alert severity="info">
              Your address changed. Press Get Shipping Options to see rates for the new address.
            </Alert>
          )}
          {!calculating && !quoteIsStale && shippingOptions.length === 0 && (
            <Typography variant="body2" color="text.secondary">
              Enter your address, then press Get Shipping Options to see rates and delivery times.
            </Typography>
          )}
          {!calculating && shippingOptions.length > 0 && (
            <FormControl component="fieldset" fullWidth>
              <RadioGroup
                value={selectedShipping?.id || ''}
                onChange={(event) => {
                  const choice = shippingOptions.find((option) => option.id === event.target.value);
                  if (choice) onSelectShipping(choice);
                }}
              >
                {shippingOptions.map((option) => (
                  <FormControlLabel
                    key={option.id}
                    value={option.id}
                    control={<Radio />}
                    sx={{ alignItems: 'flex-start', mb: 1 }}
                    label={
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 3, minWidth: { xs: 240, sm: 420 } }}>
                        <Box>
                          <Typography variant="body1">{option.method_name}</Typography>
                          <Typography variant="body2" color="text.secondary">
                            {option.shipping_days == null
                              ? 'Delivery time varies'
                              : `${option.shipping_days} ${option.shipping_days === 1 ? 'day' : 'days'}`}
                          </Typography>
                        </Box>
                        <Typography variant="body1" fontWeight={600}>
                          ${Number(option.price).toFixed(2)}
                        </Typography>
                      </Box>
                    }
                  />
                ))}
              </RadioGroup>
            </FormControl>
          )}
        </Box>
      </Stack>
    </Box>
  );
}

function PaymentStep({ amountCents, selectedShipping, checkoutData, onCreateOrder, processing }) {
  const amount = Number.isFinite(Number(amountCents)) ? Number(amountCents) : 0;
  const { formatCartTotals } = useCartFormatting();
  const totals = formatCartTotals();

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Payment Information
      </Typography>

      <Stack spacing={0.5} sx={{ mb: 3 }}>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body2">Subtotal</Typography>
          <Typography variant="body2">{totals.subtotal}</Typography>
        </Box>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body2">
            Shipping{selectedShipping ? ` (${selectedShipping.method_name})` : ''}
          </Typography>
          <Typography variant="body2">{totals.shipping}</Typography>
        </Box>
        <Box display="flex" justifyContent="space-between">
          <Typography variant="body2">Tax</Typography>
          <Typography variant="body2">{totals.tax}</Typography>
        </Box>
        <Divider sx={{ my: 1 }} />
        <Box display="flex" justifyContent="space-between">
          <Typography variant="subtitle1" fontWeight="bold">Total</Typography>
          <Typography variant="subtitle1" fontWeight="bold">{totals.total}</Typography>
        </Box>
      </Stack>

      <SquarePaymentForm
        amount={amount} // Convert to cents
        onPaymentSuccess={onCreateOrder}
        processing={processing}
      />
    </Box>
  );
}

function ConfirmationStep({ orderResult, confirmedItems = [] }) {
  if (!orderResult) {
    return (
      <Box textAlign="center">
        <CircularProgress />
        <Typography variant="h6" sx={{ mt: 2 }}>
          Processing your order...
        </Typography>
      </Box>
    );
  }

  const formatPrice = (amount) =>
    new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(amount);

  return (
    <Box>
      <Box textAlign="center" sx={{ mb: 4 }}>
        <CheckIcon sx={{ fontSize: 80, color: 'success.main', mb: 2 }} />
        <Typography variant="h4" gutterBottom>
          Order Confirmed!
        </Typography>
        <Typography variant="h6" color="text.secondary" gutterBottom>
          Order #{orderResult.order.order_number}
        </Typography>
        <Typography variant="body1" color="text.secondary">
          Thank you for your order. You will receive a confirmation email shortly.
        </Typography>
      </Box>

      {confirmedItems.length > 0 && (
        <Card sx={{ mb: 4 }}>
          <CardContent>
            <Typography variant="subtitle1" fontWeight="bold" gutterBottom>
              Items Ordered
            </Typography>
            <Stack spacing={2} divider={<Divider />}>
              {confirmedItems.map((item) => (
                <Box key={item.id} display="flex" alignItems="center" gap={2}>
                  <Avatar
                    src={item.product_image || logoImage}
                    alt={item.product_name}
                    variant="rounded"
                    sx={{ width: 64, height: 64, flexShrink: 0 }}
                  />
                  <Box flex={1} minWidth={0}>
                    <Typography variant="body1" noWrap>
                      {item.product_name}
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      Qty: {item.quantity}
                    </Typography>
                  </Box>
                  <Typography variant="body1" sx={{ flexShrink: 0 }}>
                    {formatPrice(item.total_price)}
                  </Typography>
                </Box>
              ))}
            </Stack>
          </CardContent>
        </Card>
      )}

      <Box textAlign="center">
        <Button variant="contained" size="large" href="/">
          Continue Shopping
        </Button>
      </Box>
    </Box>
  );
}
