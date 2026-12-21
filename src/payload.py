"""Versioned 16-byte traffic observation; CRC is transmission error detection."""
import struct
import binascii

LABELS = {0:'person',1:'bicycle',2:'car',3:'motorcycle',4:'bus',5:'truck'}
NAME_TO_ID = {v:k for k,v in LABELS.items()}


def encode(detection, sequence, width, height):
    if width <= 0 or height <= 0:
        raise ValueError('Positive original image dimensions required')
    if not 0 <= sequence <= 65535:
        raise ValueError('Sequence must fit uint16')
    if detection is None:
        valid, class_id, confidence, coords = 0, 255, 0, [0]*4
    else:
        class_id = NAME_TO_ID[detection['class_name']]
        score = float(detection['confidence'])
        if not 0 <= score <= 1:
            raise ValueError('Confidence outside [0,1]')
        x1,y1,x2,y2 = map(float,detection['bbox_xyxy'])
        if not (0 <= x1 <= x2 <= width and 0 <= y1 <= y2 <= height):
            raise ValueError('Bounding box outside original image')
        coords = [round(v/d*65535) for v,d in zip([x1,y1,x2,y2],[width,height,width,height])]
        valid, confidence = 1, round(score*255)
    body = struct.pack('>BBHBB4H',1,valid,sequence,class_id,confidence,*coords)
    return body + struct.pack('>H',binascii.crc_hqx(body,0xffff))


def decode(data):
    if len(data)!=16:
        raise ValueError('Expected exactly 16 bytes')
    crc = struct.unpack('>H',data[14:])[0]
    if binascii.crc_hqx(data[:14],0xffff)!=crc:
        raise ValueError('CRC16 mismatch')
    version,valid,seq,cls,confidence,*coords = struct.unpack('>BBHBB4H',data[:14])
    if version != 1 or valid not in (0,1):
        raise ValueError('Invalid version/valid')
    if valid and cls not in LABELS:
        raise ValueError('Unknown application class')
    if not valid and (cls!=255 or confidence or any(coords)):
        raise ValueError('Malformed empty observation')
    if coords[0]>coords[2] or coords[1]>coords[3]:
        raise ValueError('Unordered box')
    return dict(version=version,valid=bool(valid),sequence=seq,class_id=cls,
                class_name=LABELS.get(cls),confidence=confidence/255.,
                bbox_normalized=[v/65535. for v in coords],crc_pass=True)


def data_nibbles(data):
    if len(data)!=16: raise ValueError('Expected 16 bytes')
    return [n for b in data for n in (b>>4,b&15)]+[0]


def from_nibbles(values):
    if len(values)!=33 or values[-1]!=0 or any(not 0<=v<16 for v in values):
        raise ValueError('Invalid OFDM 33-nibble record or padding')
    return bytes((values[i]<<4)|values[i+1] for i in range(0,32,2))

# Live batches use the existing uint16 sequence field as 7-bit image / 9-bit object.
LIVE_OBJECT_BITS = 9
LIVE_OBJECT_SLOTS = 1 << LIVE_OBJECT_BITS


def live_records(observations):
    records = []
    for obs in observations:
        index = obs['sequence']
        width, height = obs['image_size']
        objects = [d for d in obs['detections'] if d['class_name'] in NAME_TO_ID] or [None]
        if len(objects) > LIVE_OBJECT_SLOTS:
            raise ValueError('Too many detections for one image')
        for slot, detection in enumerate(objects):
            sequence = index * LIVE_OBJECT_SLOTS + slot
            data = encode(detection, sequence, width, height)
            records.append(dict(sequence=sequence, image=obs['image'], payload_hex=data.hex()))
    return records
