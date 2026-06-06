from scipy.spatial import Delaunay

def calculate_delaunay_triangles(landmarks):
    return Delaunay(landmarks).simplices

def get_mean_landmarks(landmarks1, landmarks2):
    return (landmarks1 + landmarks2) / 2.0

