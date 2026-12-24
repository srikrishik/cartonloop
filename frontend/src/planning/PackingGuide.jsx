import { Component, lazy, Suspense, useEffect, useState } from 'react';
import { dimensions, formatNumber, packingFrame, productColorMap } from './data.js';
import { cartonDimensions } from './geometry.js';
import { Badge } from './shared.jsx';

const PackingScene = lazy(() => import('./PackingScene.jsx'));
let webGLSupport;

function supportsWebGL() {
  if (webGLSupport !== undefined) return webGLSupport;
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    webGLSupport = Boolean(gl);
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
  } catch {
    webGLSupport = false;
  }
  return webGLSupport;
}

class SceneBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    this.props.onFailure();
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function PackingGuide({ candidate, products }) {
  const [index, setIndex] = useState(0);
  const cartons = candidate.layout.cartons;
  const packed = cartons[index];
  const productBySku = Object.fromEntries(products.map((product) => [product.sku, product]));
  const colors = productColorMap(candidate);
  return <section className="panel packing-guide" aria-labelledby="packing-title">
    <div className="guide-header section-heading">
      <div><h2 id="packing-title">Packing workspace</h2><p className="muted">Validated layout for {candidate.layout.order_id}</p></div>
      <Badge tone="good">Geometry validated</Badge>
    </div>
    <div className="carton-bar">
      <label className="field"><span>Packing carton</span>
        <select value={index} onChange={(event) => setIndex(Number(event.target.value))}>
          {cartons.map((box, number) => <option key={box.instance_id} value={number}>
            Carton {number + 1} · {box.carton.sku}
          </option>)}
        </select>
      </label>
      <div className="carton-description">
        <strong>{packed.carton.name}</strong>
        <span>{dimensions(cartonDimensions(packed.carton))} inside · {packed.carton.kind} · {formatNumber(packed.carton.max_payload_g)} g payload limit</span>
      </div>
    </div>
    <CartonGuide key={packed.instance_id} packed={packed} products={productBySku} colors={colors} />
  </section>;
}

function CartonGuide({ packed, products, colors }) {
  const total = packed.placements.length;
  const [step, setStep] = useState(total);
  const [playing, setPlaying] = useState(false);
  const [view, setView] = useState('3d');
  const [failed, setFailed] = useState(() => !supportsWebGL());
  const [showClearance, setShowClearance] = useState(true);
  const [cameraAction, setCameraAction] = useState(null);
  const { visible, selected } = packingFrame(packed.placements, step);
  const hasClearance = packed.placements.some((placement) => placement.clearance_mm > 0);
  const useScene = view === '3d' && !failed;
  const table = <PlacementTable packed={packed} products={products} selected={selected} step={step} selectStep={setManualStep} />;
  const fallback = <div><p className="feedback">3D is unavailable here. Use the packing table and step controls below.</p>{table}</div>;

  useEffect(() => {
    if (!playing || step >= total) return;
    const timer = setTimeout(() => {
      const next = step + 1;
      setStep(next);
      if (next === total) setPlaying(false);
    }, 850);
    return () => clearTimeout(timer);
  }, [playing, step, total]);

  function setManualStep(next) {
    setPlaying(false);
    setStep(next);
  }
  function playPause() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (step === total) setStep(0);
    setPlaying(true);
  }
  function moveCamera(kind) {
    setCameraAction({ kind });
  }

  return <>
    <div className="scene-toolbar">
      <div className="view-switch compact" role="group" aria-label="Packing representation">
        <button type="button" aria-pressed={useScene} disabled={failed} onClick={() => setView('3d')}>3D view</button>
        <button type="button" aria-pressed={!useScene} onClick={() => setView('table')}>Packing table</button>
      </div>
      {useScene && <div className="inline-actions scene-controls">
        {hasClearance && <label className="check"><input type="checkbox" checked={showClearance}
          onChange={(event) => setShowClearance(event.target.checked)} />Show clearance</label>}
        <button type="button" className="camera-button" aria-label="Zoom in" onClick={() => moveCamera('in')}>+</button>
        <button type="button" className="camera-button" aria-label="Zoom out" onClick={() => moveCamera('out')}>−</button>
        <button type="button" className="text-button" onClick={() => moveCamera('reset')}>Reset camera</button>
      </div>}
    </div>
    <div className="packing-stage">
      {useScene ? <SceneBoundary fallback={fallback} onFailure={() => setFailed(true)}>
        <Suspense fallback={<div className="scene-wait" role="status">Loading the packing view…</div>}>
          <PackingScene packed={packed} visible={visible} selected={selected} colors={colors}
            labels={products} showClearance={showClearance} cameraAction={cameraAction}
            selectStep={setManualStep} onUnavailable={() => setFailed(true)} />
        </Suspense>
      </SceneBoundary> : failed ? fallback : table}
    </div>
    {useScene && <div className="scene-caption">
      <span>Drag to orbit · Scroll or pinch to zoom</span>
      {hasClearance && showClearance && <span><i className="clearance-swatch" aria-hidden="true" /> Reserved clearance</span>}
    </div>}
    <div className="placement-legend" aria-label="Product color legend">
      {packed.placements.map((placement, index) => <button type="button" key={placement.item_id}
        aria-pressed={selected?.item_id === placement.item_id}
        aria-label={`Highlight ${placement.item_id}`} onClick={() => setManualStep(index + 1)}>
        <i style={{ backgroundColor: colors[placement.product_sku] }} aria-hidden="true" />
        {products[placement.product_sku]?.name || placement.product_sku} <small>{placement.item_id}</small>
      </button>)}
    </div>
    <section className="guide-body" aria-labelledby="steps-heading">
      <div className="section-heading">
        <div><h3 id="steps-heading">Packing guide</h3><p role="status" className="muted">Step {step} of {total}</p></div>
        <div className="inline-actions guide-controls">
          <button type="button" className="button secondary" onClick={() => setManualStep(0)} disabled={step === 0 && !playing}>Restart</button>
          <button type="button" className="button secondary" onClick={() => setManualStep(step - 1)} disabled={step === 0}>Previous</button>
          <button type="button" className="button" onClick={playPause}>{playing ? 'Pause' : 'Play'}</button>
          <button type="button" className="button secondary" onClick={() => setManualStep(step + 1)} disabled={step >= total}>Next</button>
        </div>
      </div>
      <progress aria-label="Packing progress" max={total} value={step} />
      {selected ? <ItemInstruction placement={selected} product={products[selected.product_sku]} /> : <p className="muted">Start with an empty carton. Use Next or Play to reveal the first item.</p>}
      <p className="sequence-note muted">The guide shows the recorded placement sequence and cuboid envelopes. Verify handling and physical insertion before packing.</p>
    </section>
  </>;
}

function ItemInstruction({ placement, product }) {
  return <div className="item-instruction" aria-label="Current packing item">
    <div className="section-heading">
      <h3>{product?.name || placement.product_sku} <small>{placement.item_id}</small></h3>
      {product?.fragile && <Badge tone="warn">Fragile</Badge>}
    </div>
    <p>Use rotation <strong>{placement.rotation}</strong>. Set the product’s minimum corner at
      <strong> ({placement.product_origin_mm.join(', ')}) mm</strong> in backend X/Y/Z coordinates.
      {placement.supported_by ? ` Place on ${placement.supported_by}.` : ' The placement envelope starts on the floor.'}</p>
    <dl className="fact-grid">
      <div><dt>Original dimensions</dt><dd>{dimensions(placement.original_dimensions_mm)}</dd></div>
      <div><dt>Oriented dimensions</dt><dd>{dimensions(placement.oriented_dimensions_mm)}</dd></div>
      <div><dt>Mass</dt><dd>{formatNumber(placement.mass_g)} g</dd></div>
      <div><dt>Clearance per face</dt><dd>{placement.clearance_mm} mm</dd></div>
    </dl>
    {product && <ul className="reasons">
      {placement.clearance_mm > 0 && <li>Preserve the full clearance envelope. Keep padded placements free of stacking loads.</li>}
      {(product.fragile || !product.stackable) && <li>Keep other items off this product.</li>}
      {product.stackable && !product.fragile && (product.max_top_load_g == null
        ? <li>Top load is unknown. Keep other items off this product.</li>
        : <li>Declared maximum top load is {formatNumber(product.max_top_load_g)} g.</li>)}
      {product.handling_notes && <li>{product.handling_notes}</li>}
    </ul>}
  </div>;
}

function PlacementTable({ packed, products, selected, step, selectStep }) {
  return <div className="table-scroll placement-table" role="region" tabIndex={0} aria-label="Packing placement coordinates">
    <table className="data-table"><thead><tr><th scope="col">Step / product</th><th scope="col">Product origin (mm)</th>
      <th scope="col">Oriented size</th><th scope="col">Rotation</th><th scope="col">Clearance</th><th scope="col">Support</th></tr></thead>
      <tbody>{packed.placements.map((placement, index) => <tr key={placement.item_id} data-active={selected?.item_id === placement.item_id}>
        <th scope="row"><button type="button" className="text-button" onClick={() => selectStep(index + 1)}>
          {index + 1}. {products[placement.product_sku]?.name || placement.product_sku}
        </button><small>{placement.item_id} · {index < step ? 'Shown' : 'Upcoming'}</small></th>
        <td>({placement.product_origin_mm.join(', ')})</td><td>{dimensions(placement.oriented_dimensions_mm)}</td>
        <td>{placement.rotation}</td><td>{placement.clearance_mm} mm</td><td>{placement.supported_by || 'Floor'}</td>
      </tr>)}</tbody>
    </table>
  </div>;
}
