"""Independent geometry and source-mouth-coverage boundary checks; no GL/models."""
import unittest
import numpy as np
from live_dub.face_reference import LandmarkMap
from live_dub.face_warp import IdentityPatch, ReferenceDomain, warp_mask,LOWER_FACE,neck_controls
import cv2


class PassiveGeometryChecks(unittest.TestCase):
    def test_lower_face_mapping_keeps_closed_and_open_chin_inside_opaque_skin(self):
        reference=np.full((468,2),[256,230],np.float32)
        angles=np.linspace(np.pi,0,len(LOWER_FACE))
        reference[LOWER_FACE]=np.column_stack((256+110*np.cos(angles),240+100*np.sin(angles)))
        reference[33]=[200,180];reference[263]=[312,180];reference[168]=[256,215]
        reference[61]=[215,270];reference[291]=[297,270]
        reference[0]=[256,270];reference[17]=[256,290];reference[10]=[256,110]
        patch=IdentityPatch(reference,reference,lower_face=True)
        width=np.linalg.norm(reference[61]-reference[291])
        chin=reference[152]
        for opening in (0,.15,.30,.35):
            self.assertGreaterEqual(patch.generated_coverage([chin+[0,opening*width]]),.98)
        self.assertEqual(patch.generated_coverage([chin+[0,width]]),0)
        extended=neck_controls(reference)
        self.assertGreater(extended[469,1],chin[1]+width*.5)

    def test_patch_rectangle_alpha_matches_full_frame_warp(self):
        rng=np.random.default_rng(31)
        mask=np.ones((48,60),np.float32);mask[:3]=0;mask[:,:3]=0
        for angle in [-70,-23,0,19,81]:
            for scale in [.25,.8,1.4]:
                transform=cv2.getRotationMatrix2D((30,24),angle,scale)
                transform[:,2]+=rng.uniform(-20,150,2)
                expected=cv2.warpAffine(mask,transform,(192,160))
                actual=warp_mask(mask,transform,192,160)
                np.testing.assert_allclose(actual,expected,atol=1/32)
                self.assertEqual(bool((actual>=.98).any()),bool((expected>=.98).any()))
        transform=np.array([[1.,0,500],[0,1.,500]])
        self.assertFalse(warp_mask(mask,transform,192,160).any())

    def test_affine_reproduction_and_uncovered_queries(self):
        points=np.array([[10,10],[80,10],[80,80],[10,80]],np.float32)
        queries=np.array([[20,30],[50,50],[5,5]],np.float32)
        mapping=LandmarkMap(points,queries,size=100)
        matrix=np.array([[1.2,.2],[-.1,.8]])
        offset=np.array([7.,-3.])
        result=mapping.apply(points@matrix.T+offset)
        np.testing.assert_allclose(result[:2],queries[:2]@matrix.T+offset,atol=1e-5)
        self.assertEqual(mapping.valid.tolist(),[True,True,False])

    def test_person_geometry_outside_reference_canvas(self):
        points=np.array([[-20,10],[540,10],[540,550],[-20,550]],np.float32)
        mapping=LandmarkMap(points,[[0,0],[100,100]])
        self.assertTrue(mapping.valid[1])
        np.testing.assert_allclose(mapping.apply(points)[1],[100,100],atol=1e-4)

    def test_subpixel_closed_lip_triangles_retain_coverage(self):
        points=np.array([[10,10],[100,10],[100,100],[10,100],
                         [50,50],[50.002,50],[50.002,50.3],[50,50.3]],np.float32)
        query=np.array([[50.001,50.15],[50.001,50.07]],np.float32)
        mapping=LandmarkMap(points,query,size=128)
        self.assertTrue(mapping.valid.all())
        np.testing.assert_allclose(mapping.apply(points),query,atol=1e-4)

    def patch(self):
        patch=IdentityPatch.__new__(IdentityPatch)
        yy,xx=np.mgrid[:8,:8]
        patch.mapx,patch.mapy=xx.astype('f4'),yy.astype('f4')
        patch.alpha=np.ones((8,8),np.float32)
        patch.x0=patch.y0=0
        return patch

    def test_opaque_generated_mouth_rejects_underlying_tongue_pixels(self):
        patch=self.patch()
        original=np.full((20,20,3),40,np.uint8)
        tongue=original.copy();tongue[8:12,8:12]=[0,0,255]
        generated=np.full((8,8,3),[110,90,70],np.uint8)
        landmarks=np.full((468,2),10,np.float32)
        transform=np.array([[1.,0.,6.],[0.,1.,6.]])
        a,sa=patch.composite(original,generated,transform,landmarks)
        b,sb=patch.composite(tongue,generated,transform,landmarks)
        self.assertTrue(sa['mouth_replaced'] and sb['mouth_replaced'])
        np.testing.assert_array_equal(a[8:12,8:12],b[8:12,8:12])
        np.testing.assert_array_equal(a[10,10],[110,90,70])
        np.testing.assert_array_equal(a[:4],original[:4])

    def test_uncovered_source_lip_fails_without_partial_overlay(self):
        original=np.full((20,20,3),40,np.uint8)
        landmarks=np.full((468,2),2,np.float32)
        output,status=self.patch().composite(original,np.zeros((8,8,3),np.uint8),
            np.array([[1.,0.,6.],[0.,1.,6.]]),landmarks)
        self.assertFalse(status['mouth_replaced'])
        np.testing.assert_array_equal(output,original)

    def test_postwarp_source_mask_must_also_be_opaque(self):
        patch=self.patch();patch.alpha[:,:2]=0
        frame=np.zeros((12,12,3),np.uint8)
        landmarks=np.full((468,2),4,np.float32)
        moved=np.zeros((12,12),np.uint8);moved[4,1]=255
        out,state=patch.composite(frame,np.full((8,8,3),130,np.uint8),
                                  np.array([[1.,0,0],[0,1.,0]]),landmarks,source_mask=moved)
        self.assertFalse(state['mouth_replaced'])
        np.testing.assert_array_equal(out,frame)

    def test_localized_patch_preserves_cheeks_and_covers_both_mouths(self):
        patch=self.patch();patch.localized=True
        yy,xx=np.mgrid[:32,:32]
        patch.mapx,patch.mapy=xx.astype('f4'),yy.astype('f4')
        patch.alpha=np.ones((32,32),np.float32)
        frame=np.full((40,40,3),37,np.uint8)
        generated=np.full((32,32,3),180,np.uint8)
        landmarks=np.full((468,2),16,np.float32)
        source=np.zeros((40,40),np.uint8);source[14:18,12:16]=255
        contour=np.array([[16,14],[19,14],[19,18],[16,18]],np.float32)
        t=np.array([[1.,0,0],[0,1.,0]])
        output,state=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertTrue(state['mouth_replaced'])
        np.testing.assert_array_equal(output[source>0],180)
        np.testing.assert_array_equal(output[2,2],frame[2,2])
        self.assertTrue((output[15,18]==180).all())
        mutated=frame.copy();mutated[source>0]=[0,255,0]
        second,_=patch.composite(mutated,generated,t,landmarks,source_mask=source,generated_points=contour)
        np.testing.assert_array_equal(output[source>0],second[source>0])
        patch.alpha[:,:14]=0
        _,state=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertFalse(state['mouth_replaced'])

    def test_adaptive_mask_requires_both_mouth_geometries(self):
        patch=self.patch();patch.adaptive_mask=True
        with self.assertRaisesRegex(ValueError,'both source mask'):
            patch.composite(np.zeros((20,20,3),np.uint8),np.zeros((8,8,3),np.uint8),
                np.array([[1.,0.,0.],[0.,1.,0.]]),np.full((468,2),4,np.float32))

    def test_adaptive_mask_covers_valid_texture_beyond_fixed_oval(self):
        patch=self.patch();patch.localized=True;patch.direct=True
        yy,xx=np.mgrid[:32,:32]
        patch.mapx,patch.mapy=xx.astype('f4'),yy.astype('f4')
        patch.alpha=np.ones((32,32),np.float32);patch.alpha[:,:14]=0
        patch.weighted_mapx=patch.mapx*patch.alpha;patch.weighted_mapy=patch.mapy*patch.alpha
        frame=np.full((40,40,3),37,np.uint8)
        generated=np.dstack((xx*3,yy*5,xx+yy)).astype('u1')
        landmarks=np.full((468,2),16,np.float32)
        source=np.zeros((40,40),np.uint8);source[14:18,12:16]=255
        contour=np.array([[16,14],[19,14],[19,18],[16,18]],np.float32)
        t=np.array([[1.,0,0],[0,1.,0]])
        _,old=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertFalse(old['mouth_replaced'])
        patch.adaptive_mask=True;patch.mapping_support=np.ones((32,32),np.float32);patch.support_alpha=patch.mapping_support.copy()
        patch.weighted_mapx=patch.mapx.copy();patch.weighted_mapy=patch.mapy.copy()
        output,state=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertTrue(state['mouth_replaced'])
        np.testing.assert_array_equal(output[source>0],generated[:40,:40][source[:32,:32]>0])
        np.testing.assert_array_equal(output[2,2],frame[2,2])
        # A tongue in the original must have no influence on any source-mouth pixel.
        changed=frame.copy();changed[source>0]=[0,0,255]
        other,_=patch.composite(changed,generated,t,landmarks,source_mask=source,generated_points=contour)
        np.testing.assert_array_equal(output[source>0],other[source>0])
        # Invalid neutral geometry remains a hard rejection, even inside the mask.
        patch.mapping_support[:,:14]=0;patch.support_alpha[:,:14]=0
        failed,state=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertFalse(state['mouth_replaced']);np.testing.assert_array_equal(failed,frame)
        # An interior hole missed by sparse lip/contour probes must reject too.
        patch.mapping_support[:]=1;patch.support_alpha[:]=1
        patch.mapping_support[16,17]=0;patch.support_alpha[16,17]=0
        failed,state=patch.composite(frame,generated,t,landmarks,source_mask=source,generated_points=contour)
        self.assertFalse(state['mouth_replaced'])
        self.assertEqual(state['reason'],'mouth_region_exceeds_valid_texture')
        np.testing.assert_array_equal(failed,frame)

    def test_lower_face_replacement_hides_both_cheeks_and_chin_motion(self):
        patch=self.patch();patch.localized=patch.direct=patch.adaptive_mask=patch.lower_face=True
        yy,xx=np.mgrid[:64,:64]
        patch.mapx,patch.mapy=xx.astype('f4'),yy.astype('f4')
        patch.mapping_support=np.ones((64,64),np.float32)
        patch.support_alpha=np.zeros((64,64),np.float32)
        patch.support_alpha[12:60,6:58]=1
        patch.alpha=patch.support_alpha.copy()
        patch.weighted_mapx=patch.mapx.copy();patch.weighted_mapy=patch.mapy.copy()
        frame=np.full((64,64,3),50,np.uint8)
        generated=np.dstack((xx+70,yy+80,xx+yy+40)).astype('u1')
        landmarks=np.full((468,2),32,np.float32)
        source=np.zeros((64,64),np.uint8);source[29:36,27:37]=255
        contour=np.array([[28,30],[36,30],[36,36],[28,36]],np.float32)
        transform=np.array([[1.,0,0],[0,1.,0]])
        baseline,state=patch.composite(frame,generated,transform,landmarks,source_mask=source,generated_points=contour)
        self.assertTrue(state['lower_face_replaced'])
        changed=frame.copy()
        regions=[np.s_[20:26,10:18],np.s_[20:26,46:54],np.s_[49:55,25:39]]
        for region in regions:changed[region]=[0,255,0]
        output,state=patch.composite(changed,generated,transform,landmarks,source_mask=source,generated_points=contour)
        self.assertTrue(state['mouth_replaced'])
        for region in regions:
            np.testing.assert_array_equal(output[region],baseline[region])
            np.testing.assert_array_equal(output[region],generated[region])
        np.testing.assert_array_equal(output[:10],frame[:10])
        np.testing.assert_array_equal(output[:,60:],frame[:,60:])

    def test_generated_geometry_must_also_fit_patch(self):
        patch=self.patch()
        yy,xx=np.mgrid[:8,:8]
        patch.forward=np.dstack((xx,yy)).astype('f4')
        patch.forward_valid=np.ones((8,8),np.float32)
        patch.ref_origin=np.array([0,0],dtype=np.int64)
        self.assertEqual(patch.generated_coverage([[2,2],[5,5]]),1)
        self.assertEqual(patch.generated_coverage([[2,2],[12,12]]),0)


    def test_cached_reference_preserves_fields_and_rejects_other_reference(self):
        reference=np.full((292,2),256,np.float32)
        reference[[10,11,12,13]]=[[60,60],[450,60],[450,450],[60,450]]
        reference[[0,17,61,291]]=[[256,270],[256,300],[210,290],[302,290]]
        cached=ReferenceDomain(reference)
        for scale,offset in [([.95,1.02],[3.,-4.]),([1.03,.98],[-2.,3.])]:
            shape=reference*np.array(scale,np.float32)+offset
            a=IdentityPatch(reference,shape)
            b=IdentityPatch(reference,shape,cached)
            for name in ['mapx','mapy','alpha','forward','forward_valid']:
                np.testing.assert_array_equal(getattr(a,name),getattr(b,name))
        for array in [cached.reference,cached.origin,cached.mapping.points,cached.mapping.ids,cached.mapping.weights,cached.mapping.valid]:
            self.assertFalse(array.flags.writeable)
        with self.assertRaises(ValueError):
            IdentityPatch(reference+1,shape,cached)

    def test_hull_prefilter_preserves_fractional_and_thin_boundaries(self):
        for points in [np.array([[21.125,31.625],[401.4,29.1],[423.312,410.5],[18.1,401.2]],np.float32),
                       np.array([[80.2,70.3],[430.4,420.5],[430.5,420.4],[80.3,70.2]],np.float32)]:
            queries=np.concatenate((points,(points+np.roll(points,1,axis=0))/2,
                                    points.mean(0,keepdims=True)))
            a=LandmarkMap(points,queries,hull_prefilter=True)
            b=LandmarkMap(points,queries,hull_prefilter=False)
            for name in ['valid','ids','weights']:
                np.testing.assert_array_equal(getattr(a,name),getattr(b,name))

    def test_region_blend_matches_original_full_frame_arithmetic(self):
        rng=np.random.default_rng(61)
        frame=rng.integers(0,256,(24,28,3),dtype=np.uint8)
        generated=rng.integers(0,256,(8,8,3),dtype=np.uint8)
        patch=self.patch();patch.alpha[[0,-1],:]=.25;patch.alpha[:,[0,-1]]=.4
        for angle in [-27.,0.,19.]:
            transform=cv2.getRotationMatrix2D((4,4),angle,1.3)
            transform[:,2]+=[7,8]
            point=cv2.transform(np.array([[[4.,4.]]],np.float32),transform)[0,0]
            landmarks=np.tile(point,(468,1))
            result,state=patch.composite(frame,generated,transform,landmarks)
            self.assertTrue(state['mouth_replaced'])
            alpha=cv2.warpAffine(patch.alpha,transform,(28,24))
            colour=cv2.warpAffine(generated.astype('f4')*patch.alpha[:,:,None],transform,(28,24))
            expected=np.uint8(np.clip(np.rint(colour+frame.astype('f4')*(1-alpha[:,:,None])),0,255))
            np.testing.assert_array_equal(result,expected)




class CurrentBoundaryChecks(unittest.TestCase):
    def points(self):
        p=np.full((468,2),[64,70],np.float32)
        angles=np.linspace(np.pi,0,len(LOWER_FACE))
        p[LOWER_FACE]=np.column_stack((64+40*np.cos(angles),55+45*np.sin(angles)))
        p[33]=[45,30];p[263]=[83,30];p[168]=[64,45]
        p[61]=[48,70];p[291]=[80,70]
        return p

    def test_current_boundary_preserves_scene_and_opaque_mouth(self):
        from live_dub.face_warp import current_lower_support
        p=self.points();yy,xx=np.mgrid[:128,:128]
        patch=IdentityPatch.__new__(IdentityPatch);patch.lower_face=True;patch.direct=True
        patch.localized=False;patch.x0=patch.y0=0
        patch.alpha=np.ones((128,128),'f4');patch.mapping_support=patch.alpha
        patch.weighted_mapx=xx.astype('f4');patch.weighted_mapy=yy.astype('f4')
        frame=np.full((128,128,3),30,'u1');generated=np.full_like(frame,200)
        result,state=patch.composite(frame,generated,np.eye(2,3),p,boundary_landmarks=p)
        self.assertTrue(state['mouth_replaced'])
        support=current_lower_support(p,frame.shape)
        np.testing.assert_array_equal(result[support==0],frame[support==0])
        np.testing.assert_array_equal(result[70,64],[200,200,200])
        self.assertTrue((patch.last_alpha<=support).all())
        self.assertGreater(support[100,64],.98)
        moved=p.copy();moved[:,0]+=10
        shifted=current_lower_support(moved,frame.shape)
        np.testing.assert_array_equal(shifted[:,10:],support[:,:-10])

    def test_localized_adaptive_path_keeps_the_current_boundary(self):
        from live_dub.face_warp import current_lower_support
        p=self.points();yy,xx=np.mgrid[:128,:128]
        patch=IdentityPatch.__new__(IdentityPatch);patch.lower_face=True;patch.direct=True
        patch.localized=True;patch.adaptive_mask=True;patch.x0=patch.y0=0
        patch.alpha=np.ones((128,128),'f4');patch.support_alpha=patch.alpha
        patch.mapping_support=patch.alpha;patch.weighted_mapx=xx.astype('f4');patch.weighted_mapy=yy.astype('f4')
        frame=np.full((128,128,3),30,'u1');source=np.zeros((128,128),'u1');source[69:72,60:68]=1
        output,state=patch.composite(frame,np.full_like(frame,200),np.eye(2,3),p,
            source_mask=source,generated_points=np.array([[60,68],[68,68],[68,74],[60,74]],'f4'),boundary_landmarks=p)
        self.assertTrue(state['mouth_replaced'])
        support=current_lower_support(p,frame.shape)
        self.assertTrue((patch.last_alpha<=support).all())
        np.testing.assert_array_equal(output[support==0],frame[support==0])
        exposed=source.copy();exposed[70,10]=1
        contour=np.array([[60,68],[68,68],[68,74],[60,74]],'f4')
        _,unlimited=patch.composite(frame,np.full_like(frame,200),np.eye(2,3),p,source_mask=exposed,generated_points=contour)
        self.assertTrue(unlimited['mouth_replaced'])
        rejected,status=patch.composite(frame,np.full_like(frame,200),np.eye(2,3),p,source_mask=exposed,generated_points=contour,boundary_landmarks=p)
        self.assertFalse(status['mouth_replaced'])
        np.testing.assert_array_equal(rejected,frame)

    def test_boundary_does_not_admit_exposed_original_mouth(self):
        p=self.points();patch=PassiveGeometryChecks().patch();patch.lower_face=True;patch.direct=True
        yy,xx=np.mgrid[:8,:8];patch.mapping_support=patch.alpha
        patch.weighted_mapx=xx.astype('f4');patch.weighted_mapy=yy.astype('f4')
        frame=np.full((128,128,3),30,'u1')
        result,state=patch.composite(frame,np.full((8,8,3),200,'u1'),np.eye(2,3),p,boundary_landmarks=p)
        self.assertFalse(state['mouth_replaced']);np.testing.assert_array_equal(result,frame)

    def test_bad_boundary_and_unsupported_colour_path_are_refused(self):
        from live_dub.face_warp import current_lower_support
        for p in (np.zeros((4,2)),np.full((468,2),np.nan)):
            with self.assertRaises(ValueError):current_lower_support(p,(128,128,3))
        patch=PassiveGeometryChecks().patch();patch.lower_face=True
        with self.assertRaisesRegex(ValueError,'direct lower-face'):
            patch.composite(np.zeros((128,128,3),'u1'),np.zeros((8,8,3),'u1'),np.eye(2,3),self.points(),boundary_landmarks=self.points())


if __name__=='__main__': unittest.main()
